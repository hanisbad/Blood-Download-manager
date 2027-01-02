/* Windows keeps WinHTTP. Blood still compiles the Linux CLI into BloodDM.exe,
 * so the libcurl entry points must resolve. The Windows main path never calls them. */
#include <stdint.h>

int bdm_curl_init(void) {
    return -1;
}

int bdm_curl_probe(const unsigned char *url_b, unsigned int ulen,
                   long long *size_out, int *status_out, int *ranges_out) {
    (void)url_b;
    (void)ulen;
    if (size_out) *size_out = -1;
    if (status_out) *status_out = 0;
    if (ranges_out) *ranges_out = 0;
    return -1;
}

long long bdm_curl_fetch(const unsigned char *url_b, unsigned int ulen,
                         const unsigned char *path_b, unsigned int plen,
                         long long start, long long end, int expect_status) {
    (void)url_b;
    (void)ulen;
    (void)path_b;
    (void)plen;
    (void)start;
    (void)end;
    (void)expect_status;
    return -1;
}

int bdm_publish(const unsigned char *stage_b, unsigned int slen,
                const unsigned char *dest_b, unsigned int dlen) {
    (void)stage_b;
    (void)slen;
    (void)dest_b;
    (void)dlen;
    return -1;
}
