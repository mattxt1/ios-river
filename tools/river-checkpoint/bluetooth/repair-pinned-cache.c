#include <CommonCrypto/CommonDigest.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "verified-cache-plan.h"

#define CACHE_PATH "/private/var/containers/Shared/SystemGroup/systemgroup.com.apple.mobilegestaltcache/Library/Caches/com.apple.MobileGestalt.plist"
#define BACKUP_DIR "/private/var/tmp"
#define BACKUP "river-mg-cache-20h392-slot48.original"

_Static_assert(PINNED_SIZE > 0 && PINNED_SIZE <= 1024 * 1024, "cache size");
_Static_assert(PINNED_OFFSET < PINNED_SIZE, "slot offset");

static unsigned char source[PINNED_SIZE];
static unsigned char other[PINNED_SIZE];

static bool same_identity(const struct stat *left, const struct stat *right)
{
    return left->st_dev == right->st_dev && left->st_ino == right->st_ino &&
        left->st_mode == right->st_mode && left->st_uid == right->st_uid &&
        left->st_gid == right->st_gid && left->st_flags == right->st_flags &&
        left->st_nlink == right->st_nlink && left->st_size == right->st_size;
}

static bool same_version(const struct stat *left, const struct stat *right)
{
    return same_identity(left, right) &&
        left->st_mtimespec.tv_sec == right->st_mtimespec.tv_sec &&
        left->st_mtimespec.tv_nsec == right->st_mtimespec.tv_nsec &&
        left->st_ctimespec.tv_sec == right->st_ctimespec.tv_sec &&
        left->st_ctimespec.tv_nsec == right->st_ctimespec.tv_nsec;
}

static bool exact_read(int fd, unsigned char *data, struct stat *initial)
{
    struct stat last;
    if (fstat(fd, initial) || !S_ISREG(initial->st_mode) || initial->st_nlink != 1 ||
        initial->st_size != PINNED_SIZE)
        return false;
    size_t pos = 0;
    while (pos < PINNED_SIZE) {
        ssize_t count = pread(fd, data + pos, PINNED_SIZE - pos, (off_t)pos);
        if (count > 0)
            pos += (size_t)count;
        else if (count < 0 && errno == EINTR)
            continue;
        else
            return false;
    }
    return !fstat(fd, &last) && same_version(initial, &last);
}

static bool pinned(const unsigned char *bytes, const unsigned char *sha)
{
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    return CC_SHA256(bytes, PINNED_SIZE, digest) && !memcmp(digest, sha, sizeof(digest));
}

static bool write_all(int fd, const unsigned char *bytes)
{
    size_t pos = 0;
    while (pos < PINNED_SIZE) {
        ssize_t count = write(fd, bytes + pos, PINNED_SIZE - pos);
        if (count > 0)
            pos += (size_t)count;
        else if (count < 0 && errno == EINTR)
            continue;
        else
            return false;
    }
    return fsync(fd) == 0;
}

static bool cache_still_matches(const struct stat *expected)
{
    struct stat live;
    return !lstat(CACHE_PATH, &live) && same_version(expected, &live);
}

int main(int argc, char **argv)
{
    if (argc != 2 || geteuid() != 0)
        return 64;
    bool undo = !strcmp(argv[1], "restore");
    if (!undo && strcmp(argv[1], "apply"))
        return 64;
    alarm(12);
    const unsigned char *expected = undo ? candidate_sha : original_sha;
    const unsigned char *target = undo ? original_sha : candidate_sha;
    unsigned char from = undo ? 0 : 1;
    unsigned char to = undo ? 1 : 0;
    struct stat initial, current, backup_stat;
    int file = open(CACHE_PATH, O_RDWR | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (file < 0 || !exact_read(file, source, &initial) || !pinned(source, expected) ||
        source[PINNED_OFFSET] != from || !cache_still_matches(&initial)) {
        puts("cache_repair=refused writes=0 reason=preimage");
        return 0;
    }

    int directory = open(BACKUP_DIR, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    int backup = -1;
    if (directory >= 0 && !undo) {
        backup = openat(directory, BACKUP, O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
        if (backup >= 0 && (!write_all(backup, source) || fsync(directory))) {
            puts("cache_repair=refused writes=0 reason=backup_write");
            return 0;
        }
    } else if (directory >= 0) {
        backup = openat(directory, BACKUP, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    }
    if (backup < 0 || !exact_read(backup, other, &backup_stat) ||
        backup_stat.st_uid != 0 || (backup_stat.st_mode & 077) || !pinned(other, original_sha)) {
        puts("cache_repair=refused writes=0 reason=backup_verify");
        return 0;
    }

    // Revalidate both the opened inode and the path immediately before the
    // only cache store. The backup and full-byte target must already match.
    if (!exact_read(file, source, &current) || !same_version(&initial, &current) ||
        !pinned(source, expected) || !cache_still_matches(&current)) {
        puts("cache_repair=refused writes=0 reason=drift");
        return 0;
    }
    source[PINNED_OFFSET] = to;
    if (!pinned(source, target)) {
        puts("cache_repair=refused writes=0 reason=target");
        return 0;
    }

    if (pwrite(file, &to, 1, PINNED_OFFSET) != 1 || fsync(file) ||
        !exact_read(file, other, &current) || !same_identity(&initial, &current) ||
        !cache_still_matches(&current) || !pinned(other, target)) {
        puts("cache_repair=uncertain preserve_backup=1");
        return 0;
    }
    printf("cache_repair=%s writes=1 offset=%u inode_preserved=1 backup_verified=1 target_verified=1\n",
           undo ? "restored" : "invalidated", PINNED_OFFSET);
    return 0;
}
