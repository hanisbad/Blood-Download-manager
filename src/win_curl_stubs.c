/* Windows never calls the Linux libcurl engine. The shared binary still
 * links linux.blood, so these symbols must resolve. A call would be a bug. */
#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint32_t status;
    uint32_t ranges;
    int64_t length;
} probe_out_t;

typedef struct {
    int64_t written;
} fetch_out_t;

int bdm_curl_probe(const unsigned char *url, size_t ulen, probe_out_t *out) {
    (void)url;
    (void)ulen;
    if (out) {
        out->status = 0;
        out->ranges = 0;
        out->length = -1;
    }
    return -1;
}

int bdm_curl_fetch_range(const unsigned char *url, size_t ulen,
                         const unsigned char *dest, size_t dlen,
                         int64_t start, int64_t end) {
    (void)url;
    (void)ulen;
    (void)dest;
    (void)dlen;
    (void)start;
    (void)end;
    return -1;
}

int bdm_curl_fetch_all(const unsigned char *url, size_t ulen,
                       const unsigned char *dest, size_t dlen, fetch_out_t *out) {
    (void)url;
    (void)ulen;
    (void)dest;
    (void)dlen;
    if (out) out->written = 0;
    return -1;
}

int bdm_publish_noreplace(const unsigned char *staging, size_t slen,
                          const unsigned char *dest, size_t dlen) {
    (void)staging;
    (void)slen;
    (void)dest;
    (void)dlen;
    return -1;
}
