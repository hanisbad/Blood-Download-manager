#define _GNU_SOURCE
#include <curl/curl.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int g_ready = 0;

static char *dup_bytes(const unsigned char *p, unsigned int n) {
    char *s = (char *)malloc((size_t)n + 1);
    if (!s) return NULL;
    if (n && p) memcpy(s, p, n);
    s[n] = 0;
    return s;
}

static void apply_tls(CURL *c) {
    const char *ca = getenv("SSL_CERT_FILE");
    const char *dir = getenv("SSL_CERT_DIR");
    /* System libcurl on this platform ignores SSL_CERT_FILE. Pass it through. */
    if (ca && ca[0]) curl_easy_setopt(c, CURLOPT_CAINFO, ca);
    if (dir && dir[0]) curl_easy_setopt(c, CURLOPT_CAPATH, dir);
    curl_easy_setopt(c, CURLOPT_SSL_VERIFYPEER, 1L);
    curl_easy_setopt(c, CURLOPT_SSL_VERIFYHOST, 2L);
}

static void apply_common(CURL *c, const char *url) {
    curl_easy_setopt(c, CURLOPT_URL, url);
    curl_easy_setopt(c, CURLOPT_FOLLOWLOCATION, 1L);
    curl_easy_setopt(c, CURLOPT_MAXREDIRS, 8L);
    curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, 30L);
    curl_easy_setopt(c, CURLOPT_USERAGENT, "BloodDM/0.6.6");
    curl_easy_setopt(c, CURLOPT_ACCEPT_ENCODING, "");
    apply_tls(c);
}

int bdm_curl_init(void) {
    if (g_ready) return 0;
    if (curl_global_init(CURL_GLOBAL_DEFAULT) != 0) return -1;
    g_ready = 1;
    return 0;
}

typedef struct {
    char *data;
    size_t len;
    size_t cap;
} hdr_t;

static size_t header_cb(char *p, size_t s, size_t n, void *u) {
    hdr_t *h = (hdr_t *)u;
    size_t add = s * n;
    if (h->len + add + 1 > h->cap) {
        size_t cap = h->cap ? h->cap * 2 : 4096;
        while (cap < h->len + add + 1) cap *= 2;
        if (cap > 65536) return 0;
        char *next = (char *)realloc(h->data, cap);
        if (!next) return 0;
        h->data = next;
        h->cap = cap;
    }
    memcpy(h->data + h->len, p, add);
    h->len += add;
    h->data[h->len] = 0;
    return add;
}

static size_t discard_cb(char *p, size_t s, size_t n, void *u) {
    (void)p;
    (void)u;
    return s * n;
}

static int header_has_ranges(const char *hdr) {
    if (!hdr) return 0;
    for (const char *p = hdr; *p; p++) {
        if ((p == hdr || p[-1] == '\n') &&
            (strncasecmp(p, "Accept-Ranges:", 14) == 0)) {
            const char *v = p + 14;
            while (*v == ' ' || *v == '\t') v++;
            if (strncasecmp(v, "bytes", 5) == 0) return 1;
        }
    }
    return 0;
}

static long long content_range_total(const char *hdr) {
    if (!hdr) return -1;
    for (const char *p = hdr; *p; p++) {
        if ((p == hdr || p[-1] == '\n') &&
            (strncasecmp(p, "Content-Range:", 14) == 0)) {
            const char *slash = strchr(p, '/');
            if (!slash) return -1;
            slash++;
            if (*slash == '*') return -1;
            return strtoll(slash, NULL, 10);
        }
    }
    return -1;
}

/* Probe URL. Writes size, HTTP status and range support. Returns 0 on success. */
int bdm_curl_probe(const unsigned char *url_b, unsigned int ulen,
                   long long *size_out, int *status_out, int *ranges_out) {
    if (size_out) *size_out = -1;
    if (status_out) *status_out = 0;
    if (ranges_out) *ranges_out = 0;
    if (bdm_curl_init() != 0) return -1;
    char *url = dup_bytes(url_b, ulen);
    if (!url) return -2;
    CURL *c = curl_easy_init();
    if (!c) {
        free(url);
        return -3;
    }
    hdr_t hdr = {0};
    apply_common(c, url);
    curl_easy_setopt(c, CURLOPT_RANGE, "0-0");
    curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, discard_cb);
    curl_easy_setopt(c, CURLOPT_HEADERFUNCTION, header_cb);
    curl_easy_setopt(c, CURLOPT_HEADERDATA, &hdr);
    CURLcode rc = curl_easy_perform(c);
    long status = 0;
    curl_off_t clen = -1;
    curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &status);
    curl_easy_getinfo(c, CURLINFO_CONTENT_LENGTH_DOWNLOAD_T, &clen);
    curl_easy_cleanup(c);
    free(url);
    if (status_out) *status_out = (int)status;
    if (rc != CURLE_OK) {
        free(hdr.data);
        return -(int)rc;
    }
    if (status == 206) {
        long long total = content_range_total(hdr.data);
        if (size_out) *size_out = total;
        if (ranges_out) *ranges_out = total > 0 ? 1 : 0;
        free(hdr.data);
        return total > 0 ? 0 : -4;
    }
    if (status == 200) {
        if (size_out) *size_out = (long long)clen;
        if (ranges_out) *ranges_out = header_has_ranges(hdr.data);
        free(hdr.data);
        return 0;
    }
    free(hdr.data);
    return -5;
}

typedef struct {
    int fd;
    long long offset;
    long long written;
    long long limit;
} sink_t;

static size_t pwrite_cb(char *p, size_t s, size_t n, void *u) {
    sink_t *sk = (sink_t *)u;
    size_t len = s * n;
    if (sk->limit >= 0 && sk->written + (long long)len > sk->limit) return 0;
    size_t done = 0;
    while (done < len) {
        ssize_t w = pwrite(sk->fd, p + done, len - done, (off_t)(sk->offset + sk->written));
        if (w < 0) {
            if (errno == EINTR) continue;
            return 0;
        }
        if (w == 0) return 0;
        done += (size_t)w;
        sk->written += w;
    }
    return len;
}

/* Fetch URL into path. start/end inclusive; end < 0 streams the whole body from 0.
   expect_status is 200 or 206. Returns bytes written or a negative error. */
long long bdm_curl_fetch(const unsigned char *url_b, unsigned int ulen,
                         const unsigned char *path_b, unsigned int plen,
                         long long start, long long end, int expect_status) {
    if (bdm_curl_init() != 0) return -1;
    char *url = dup_bytes(url_b, ulen);
    char *path = dup_bytes(path_b, plen);
    if (!url || !path) {
        free(url);
        free(path);
        return -2;
    }
    int fd = open(path, O_RDWR | O_NOFOLLOW);
    if (fd < 0) {
        free(url);
        free(path);
        return -3;
    }
    CURL *c = curl_easy_init();
    if (!c) {
        close(fd);
        free(url);
        free(path);
        return -4;
    }
    sink_t sink;
    sink.fd = fd;
    sink.offset = start < 0 ? 0 : start;
    sink.written = 0;
    sink.limit = (end >= start && start >= 0) ? (end - start + 1) : -1;
    apply_common(c, url);
    if (end >= start && start >= 0) {
        char range[80];
        snprintf(range, sizeof range, "%lld-%lld", start, end);
        curl_easy_setopt(c, CURLOPT_RANGE, range);
    }
    curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, pwrite_cb);
    curl_easy_setopt(c, CURLOPT_WRITEDATA, &sink);
    CURLcode rc = curl_easy_perform(c);
    long status = 0;
    curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &status);
    curl_easy_cleanup(c);
    if (fsync(fd) != 0 && rc == CURLE_OK) rc = CURLE_WRITE_ERROR;
    close(fd);
    free(url);
    free(path);
    if (rc != CURLE_OK) return -(int)rc;
    if (expect_status && status != expect_status) return -6;
    if (sink.limit >= 0 && sink.written != sink.limit) return -7;
    return sink.written;
}

/* Publish staging to dest without replacing an existing file. 0 = ok. */
int bdm_publish(const unsigned char *stage_b, unsigned int slen,
                const unsigned char *dest_b, unsigned int dlen) {
    char *stage = dup_bytes(stage_b, slen);
    char *dest = dup_bytes(dest_b, dlen);
    if (!stage || !dest) {
        free(stage);
        free(dest);
        return -1;
    }
    if (link(stage, dest) != 0) {
        int err = errno;
        free(stage);
        free(dest);
        return err == EEXIST ? -2 : -3;
    }
    if (unlink(stage) != 0) {
        /* Destination is published. Leave the extra link rather than delete dest. */
    }
    free(stage);
    free(dest);
    return 0;
}
