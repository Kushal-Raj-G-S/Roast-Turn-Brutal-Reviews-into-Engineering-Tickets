"""Hand memory a finished job used back to the system."""

import ctypes
import gc


def release_memory() -> None:
    """
    Python frees a big upload's memory but the C allocator keeps it, about 60 MB
    after 10,000 reviews. On a 512 MB server the next job then runs out, and the
    server doesn't crash: it swaps, and stops answering for minutes.
    """
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):  # not Linux with glibc
        pass
