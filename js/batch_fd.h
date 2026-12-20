// The descriptor channel is private to one sequential batch lane. The
// cache owner enqueues a sealed object before the worker reads its size.
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

static int object_socket = -1;

static const uint8_t *map_object(size_t size) {
    char marker;
    struct iovec iov = {&marker, 1};
    union { struct cmsghdr align; char data[CMSG_SPACE(sizeof(int))]; } control;
    struct msghdr message = {
        .msg_iov = &iov, .msg_iovlen = 1,
        .msg_control = control.data, .msg_controllen = sizeof(control.data)
    };
    if (object_socket < 0 || !size || size > LIMIT ||
        recvmsg(object_socket, &message, MSG_DONTWAIT | MSG_CMSG_CLOEXEC) != 1 ||
        marker != 'J' || (message.msg_flags & (MSG_TRUNC | MSG_CTRUNC))) exit(2);
    struct cmsghdr *header = CMSG_FIRSTHDR(&message);
    if (!header || header->cmsg_level != SOL_SOCKET || header->cmsg_type != SCM_RIGHTS ||
        header->cmsg_len != CMSG_LEN(sizeof(int)) || CMSG_NXTHDR(&message, header)) exit(2);
    int fd;
    memcpy(&fd, CMSG_DATA(header), sizeof(fd));
    int required = F_SEAL_WRITE | F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_SEAL;
    int seals = fcntl(fd, F_GET_SEALS);
    struct stat st;
    if (seals < 0 || (seals & required) != required || fstat(fd, &st) ||
        !S_ISREG(st.st_mode) || st.st_size != (off_t)size) exit(2);
    void *addr = mmap(NULL, size, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (addr == MAP_FAILED) exit(2);
    return addr;
}
