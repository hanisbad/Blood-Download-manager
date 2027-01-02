#define _GNU_SOURCE
#include <curl/curl.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static pthread_once_t g_once = PTHREAD_ONCE_INIT;
static int g_ready = 0;

static void init_once(void) {
    g_ready = curl_global_init(CURL_GLOBAL_DEFAULT) == 0;
}

static int ensure_curl(void) {
    pthread_once(&g_once, init_once);
    return g_ready ? 0 : -1;
}

static void apply_tls(CURL *c) {
    const char *ca = getenv("SSL_CERT_FILE");
    curl_easy_setopt(c, CURLOPT_SSL_VERIFYPEER, 1L);
    curl_easy_setopt(c, CURLOPT_SSL_VERIFYHOST, 2L);
    curl_easy_setopt(c, CURLOPT_FOLLOWLOCATION, 1L);
    curl_easy_setopt(c, CURLOPT_MAXREDIRS, 8L);
    curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(c, CURLOPT_USERAGENT, "BloodDM/0.6");
    curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, 30L);
    curl_easy_setopt(c, CURLOPT_TCP_KEEPALIVE, 1L);
    if (ca && ca[0]) {
        curl_easy_setopt(c, CURLOPT_CAINFO, ca);
    }
}

static char *dup_url(const unsigned char *url, size_t n) {
    if (!url || n == 0 || n > 16384) return NULL;
    char *s = malloc(n + 1);
    if (!s) return NULL;
    memcpy(s, url, n);
    s[n] = 0;
    return s;
}

static char *dup_path(const unsigned char *path, size_t n) {
    if (!path || n == 0 || n > 4096) return NULL;
    char *s = malloc(n + 1);
    if (!s) return NULL;
    memcpy(s, path, n);
    s[n] = 0;
    return s;
}

typedef struct {
    unsigned char *data;
    size_t len;
    size_t cap;
    size_t max;
} buf_t;

static size_t buf_cb(char *p, size_t s, size_t n, void *u) {
    buf_t *b = (buf_t *)u;
    size_t add = s * n;
    if (add == 0) return 0;
    if (b->len + add > b->max) return 0;
    if (b->len + add > b->cap) {
        size_t cap = b->cap ? b->cap : 4096;
        while (cap < b->len + add) cap *= 2;
        unsigned char *next = realloc(b->data, cap);
        if (!next) return 0;
        b->data = next;
        b->cap = cap;
    }
    memcpy(b->data + b->len, p, add);
    b->len += add;
    return add;
}

static size_t discard_cb(char *p, size_t s, size_t n, void *u) {
    (void)p;
    (void)u;
    return s * n;
}

typedef struct {
    int fd;
    long long start;
    long long end;
    long long written;
} part_t;

static size_t pwrite_cb(char *p, size_t s, size_t n, void *u) {
    part_t *pt = (part_t *)u;
    size_t len = s * n;
    long long expected = pt->end - pt->start + 1;
    if (pt->written + (long long)len > expected) return 0;
    size_t done = 0;
    while (done < len) {
        ssize_t w = pwrite(pt->fd, p + done, len - done, (off_t)(pt->start + pt->written));
        if (w <= 0) return 0;
        done += (size_t)w;
        pt->written += w;
    }
    return len;
}

typedef struct {
    uint32_t status;
    uint32_t ranges;
    int64_t length;
} probe_out_t;

typedef struct {
    int64_t written;
} fetch_out_t;

/* Probe URL. On success writes HTTP status, content length (or -1), and
 * whether a bytes=0-0 request returned 206. Returns 0 on success. */
int bdm_curl_probe(const unsigned char *url, size_t ulen, probe_out_t *out) {
    uint32_t *status = out ? &out->status : NULL;
    int64_t *length = out ? &out->length : NULL;
    uint32_t *ranges = out ? &out->ranges : NULL;
    if (status) *status = 0;
    if (length) *length = -1;
    if (ranges) *ranges = 0;
    if (ensure_curl() != 0) return -1;
    char *u = dup_url(url, ulen);
    if (!u) return -2;
    CURL *c = curl_easy_init();
    if (!c) {
        free(u);
        return -3;
    }
    apply_tls(c);
    curl_easy_setopt(c, CURLOPT_URL, u);
    curl_easy_setopt(c, CURLOPT_NOBODY, 1L);
    curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, discard_cb);
    CURLcode rc = curl_easy_perform(c);
    long code = 0;
    curl_off_t clen = -1;
    curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &code);
    curl_easy_getinfo(c, CURLINFO_CONTENT_LENGTH_DOWNLOAD_T, &clen);
    curl_easy_cleanup(c);
    if (rc != CURLE_OK || (code != 200 && code != 204)) {
        /* Some origins reject HEAD. Fall back to a one-byte range GET. */
        c = curl_easy_init();
        if (!c) {
            free(u);
            return -3;
        }
        apply_tls(c);
        curl_easy_setopt(c, CURLOPT_URL, u);
        curl_easy_setopt(c, CURLOPT_RANGE, "0-0");
        curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, discard_cb);
        rc = curl_easy_perform(c);
        code = 0;
        clen = -1;
        curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &code);
        curl_easy_getinfo(c, CURLINFO_CONTENT_LENGTH_DOWNLOAD_T, &clen);
        if (rc == CURLE_OK && code == 206) {
            /* Content-Range total is recovered below if needed. */
        }
        curl_easy_cleanup(c);
        if (rc != CURLE_OK) {
            free(u);
            return -4;
        }
    }
    if (status) *status = (uint32_t)code;
    if (length && clen >= 0) *length = (int64_t)clen;
    if (code == 206 && length) {
        /* HEAD is unused on this path; recover total from a ranged GET. */
        c = curl_easy_init();
        if (c) {
            buf_t hdr = {0};
            hdr.max = 65536;
            apply_tls(c);
            curl_easy_setopt(c, CURLOPT_URL, u);
            curl_easy_setopt(c, CURLOPT_RANGE, "0-0");
            curl_easy_setopt(c, CURLOPT_HEADERFUNCTION, buf_cb);
            curl_easy_setopt(c, CURLOPT_HEADERDATA, &hdr);
            curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, discard_cb);
            if (curl_easy_perform(c) == CURLE_OK && hdr.data) {
                char *text = malloc(hdr.len + 1);
                if (text) {
                    memcpy(text, hdr.data, hdr.len);
                    text[hdr.len] = 0;
                    char *cr = strcasestr(text, "content-range:");
                    if (cr) {
                        char *slash = strrchr(cr, '/');
                        if (slash && slash[1] && slash[1] != '*') {
                            *length = strtoll(slash + 1, NULL, 10);
                        }
                    }
                    free(text);
                }
            }
            free(hdr.data);
            curl_easy_cleanup(c);
        }
        if (ranges) *ranges = 1;
    } else if (code == 200) {
        c = curl_easy_init();
        if (c) {
            apply_tls(c);
            curl_easy_setopt(c, CURLOPT_URL, u);
            curl_easy_setopt(c, CURLOPT_RANGE, "0-0");
            curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, discard_cb);
            if (curl_easy_perform(c) == CURLE_OK) {
                long rcode = 0;
                curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &rcode);
                if (ranges) *ranges = rcode == 206 ? 1 : 0;
                if (rcode == 206 && length && *length < 0) {
                    /* keep previous length */
                }
            }
            curl_easy_cleanup(c);
        }
    }
    free(u);
    return (code == 200 || code == 206) ? 0 : -5;
}

/* Download inclusive byte range [start, end] into dest via pwrite.
 * dest must already exist. Returns 0 on success. */
int bdm_curl_fetch_range(const unsigned char *url, size_t ulen,
                         const unsigned char *dest, size_t dlen,
                         int64_t start, int64_t end) {
    if (start < 0 || end < start) return -2;
    if (ensure_curl() != 0) return -1;
    char *u = dup_url(url, ulen);
    char *path = dup_path(dest, dlen);
    if (!u || !path) {
        free(u);
        free(path);
        return -2;
    }
    int fd = open(path, O_RDWR);
    if (fd < 0) {
        free(u);
        free(path);
        return -3;
    }
    CURL *c = curl_easy_init();
    if (!c) {
        close(fd);
        free(u);
        free(path);
        return -4;
    }
    part_t part = { fd, start, end, 0 };
    char range[80];
    snprintf(range, sizeof range, "%lld-%lld", (long long)start, (long long)end);
    apply_tls(c);
    curl_easy_setopt(c, CURLOPT_URL, u);
    curl_easy_setopt(c, CURLOPT_RANGE, range);
    curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, pwrite_cb);
    curl_easy_setopt(c, CURLOPT_WRITEDATA, &part);
    CURLcode rc = curl_easy_perform(c);
    long code = 0;
    curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &code);
    curl_easy_cleanup(c);
    close(fd);
    free(u);
    free(path);
    long long expected = end - start + 1;
    if (rc != CURLE_OK) return -5;
    if (code != 206 && !(code == 200 && start == 0)) return -6;
    if (part.written != expected) return -7;
    return 0;
}

/* Stream a full GET (no Range) into dest, truncating dest first. */
int bdm_curl_fetch_all(const unsigned char *url, size_t ulen,
                       const unsigned char *dest, size_t dlen, fetch_out_t *out) {
    int64_t *written = out ? &out->written : NULL;
    if (written) *written = 0;
    if (ensure_curl() != 0) return -1;
    char *u = dup_url(url, ulen);
    char *path = dup_path(dest, dlen);
    if (!u || !path) {
        free(u);
        free(path);
        return -2;
    }
    int fd = open(path, O_RDWR);
    if (fd < 0) {
        free(u);
        free(path);
        return -3;
    }
    if (ftruncate(fd, 0) != 0) {
        close(fd);
        free(u);
        free(path);
        return -3;
    }
    CURL *c = curl_easy_init();
    if (!c) {
        close(fd);
        free(u);
        free(path);
        return -4;
    }
    part_t part = { fd, 0, 0x7fffffffffffffffLL, 0 };
    apply_tls(c);
    curl_easy_setopt(c, CURLOPT_URL, u);
    curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, pwrite_cb);
    curl_easy_setopt(c, CURLOPT_WRITEDATA, &part);
    CURLcode rc = curl_easy_perform(c);
    long code = 0;
    curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &code);
    curl_easy_cleanup(c);
    if (ftruncate(fd, (off_t)part.written) != 0) rc = CURLE_WRITE_ERROR;
    close(fd);
    free(u);
    free(path);
    if (written) *written = part.written;
    if (rc != CURLE_OK) return -5;
    if (code != 200) return -6;
    return 0;
}

/* Publish staging to dest without replacing an existing dest. */
int bdm_publish_noreplace(const unsigned char *staging, size_t slen,
                          const unsigned char *dest, size_t dlen) {
    char *from = dup_path(staging, slen);
    char *to = dup_path(dest, dlen);
    if (!from || !to) {
        free(from);
        free(to);
        return -1;
    }
    int rc = 0;
    if (link(from, to) != 0) {
        rc = (errno == EEXIST) ? -2 : -3;
    } else if (unlink(from) != 0) {
        rc = -4;
    }
    free(from);
    free(to);
    return rc;
}
