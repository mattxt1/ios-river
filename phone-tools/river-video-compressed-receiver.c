/* SPDX-License-Identifier: MIT
 * One pinned gzip -> signed renderer. No child, dlopen, overwrite or retry.
 * Signals exit without publication/cleanup; coordinator owns any remaining temp.
 */
#include <CommonCrypto/CommonDigest.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/stdio.h>
#include <unistd.h>
#include <zlib.h>

#ifndef RX_DEADLINE_SECONDS
#define RX_DEADLINE_SECONDS 90
#endif
#define RX_INPUT_BYTES 4370433u
#define RX_OUTPUT_BYTES 20091616u
#define RX_INPUT_SHA "f739aa132cceed88eb0e0813987fa47fad0b342276472e842e8952f739a26b18"
#ifndef RX_OUTPUT_SHA
#define RX_OUTPUT_SHA "68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715"
#endif
#define RX_DEST "/private/var/tmp/river-video-nv12-v1.dylib"
static void stopped(int sig) { _exit(sig == SIGALRM ? 124 : 128 + sig); }
static int fault(const char *name) {
#ifdef RX_HOST_TEST
    const char *value = getenv("RIVER_RX_FAULT");
    return value && strcmp(value, name) == 0;
#else
    (void)name; return 0;
#endif
}
static int digest_matches(CC_SHA256_CTX *ctx, const char *expected) {
    unsigned char digest[32]; char hex[65];
    CC_SHA256_Final(digest, ctx);
    for (unsigned i=0; i<32; ++i) snprintf(hex+2*i, 3, "%02x", digest[i]);
    return strcmp(hex, expected) == 0;
}
static int absent(const char *name) {
    struct stat st;
    return lstat(name, &st) == -1 && errno == ENOENT;
}
int main(int argc, char **argv) {
    if (argc != 2) return 2;
#ifndef RX_HOST_TEST
    if (strcmp(argv[1], RX_DEST) != 0) return 2;
#endif
    char temp[1024];
    if (snprintf(temp, sizeof(temp), "%s.rvz", argv[1]) >= (int)sizeof(temp)) return 2;
    struct sigaction action; memset(&action, 0, sizeof(action));
    action.sa_handler = stopped; sigemptyset(&action.sa_mask);
    int signals[] = {SIGALRM, SIGTERM, SIGINT, SIGHUP};
    for (unsigned i=0; i<sizeof(signals)/sizeof(signals[0]); ++i)
        if (sigaction(signals[i], &action, NULL) != 0) return 21;
    alarm(RX_DEADLINE_SECONDS); /* Includes input EOF, inflate, writes, fsync/publication. */
    if (!absent(argv[1]) || !absent(temp)) return 21;
    int fd = open(temp, O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC, 0600);
    if (fd < 0) return 21;
    struct stat owned;
    if (fstat(fd, &owned) != 0) { close(fd); return 21; }
    z_stream z; memset(&z, 0, sizeof(z));
    int initialized = 0, published = 0, ok = 0, ended = 0;
    size_t input_bytes = 0, output_bytes = 0;
    unsigned char input[16384], output[16384];
    CC_SHA256_CTX input_hash, output_hash;
    CC_SHA256_Init(&input_hash); CC_SHA256_Init(&output_hash);
    if (inflateInit2(&z, 15+16) != Z_OK) goto done;
    initialized = 1;
    for (;;) {
        ssize_t count = read(STDIN_FILENO, input, sizeof(input));
        if (count < 0) { if (errno == EINTR) continue; goto done; }
        if (count == 0) break;
        if (ended || (size_t)count > RX_INPUT_BYTES-input_bytes) goto done;
        input_bytes += (size_t)count;
        CC_SHA256_Update(&input_hash, input, (CC_LONG)count);
        z.next_in = input; z.avail_in = (uInt)count;
        while (z.avail_in) {
            uInt before = z.avail_in;
            z.next_out = output; z.avail_out = sizeof(output);
            int code = inflate(&z, Z_NO_FLUSH);
            if (code != Z_OK && code != Z_STREAM_END) goto done;
            size_t produced = sizeof(output)-z.avail_out;
            if (produced > RX_OUTPUT_BYTES-output_bytes) goto done;
            if (fault("write")) goto done;
            for (size_t at=0; at<produced;) {
                ssize_t written = write(fd, output+at, produced-at);
                if (written < 0 && errno == EINTR) continue;
                if (written <= 0) goto done;
                at += (size_t)written;
            }
            CC_SHA256_Update(&output_hash, output, (CC_LONG)produced);
            output_bytes += produced;
            if (code == Z_STREAM_END) { ended=1; if (z.avail_in) goto done; break; }
            if (!produced && z.avail_in == before) goto done;
        }
    }
    if (!ended || input_bytes != RX_INPUT_BYTES || output_bytes != RX_OUTPUT_BYTES ||
        !digest_matches(&input_hash, RX_INPUT_SHA) || !digest_matches(&output_hash, RX_OUTPUT_SHA)) goto done;
    if (fault("fsync") || fchmod(fd, 0700) != 0 || fsync(fd) != 0) goto done;
    if (close(fd) != 0) { fd=-1; goto done; }
    fd=-1;
#ifdef RX_HOST_TEST
    if (fault("collision")) { int other=open(argv[1],O_WRONLY|O_CREAT|O_EXCL,0600); if(other>=0){(void)write(other,"foreign",7);close(other);} }
#endif
    if (fault("publish-wait")) pause();
    /* Darwin exclusive rename refuses even dangling symlink collisions atomically. */
    if (renamex_np(temp, argv[1], RENAME_EXCL) != 0) goto done;
    published=1; ok=1;
    printf("receiver_ok input_bytes=%zu output_bytes=%zu sha256=%s\n", input_bytes, output_bytes, RX_OUTPUT_SHA);
 done:
    if (initialized) inflateEnd(&z);
    if (fd >= 0) close(fd);
    if (!published) {
        struct stat now;
        /* Never remove a replacement inode or a preexisting collision. */
        if (lstat(temp,&now)==0 && now.st_dev==owned.st_dev && now.st_ino==owned.st_ino && !fault("cleanup"))
            (void)unlink(temp);
    }
    alarm(0);
    return ok ? 0 : 21;
}
