"""Resource-bounded archive parser. Never executes submission contents."""

import errno
import resource
import sys
from pathlib import Path

from .artifacts import ArchiveLimits, ArtifactStore
from .codec import loads


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    if sys.platform != "darwin":
        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    limits = ArchiveLimits(**loads(sys.argv[3]))
    resource.setrlimit(resource.RLIMIT_FSIZE, (limits.file_bytes, limits.file_bytes))
    store = ArtifactStore(Path(sys.argv[2]).parent, limits)
    try:
        store._extract_bounded(Path(sys.argv[1]), Path(sys.argv[2]))
    except Exception as error:
        print(f"{type(error).__name__}: {str(error)[:256]}", file=sys.stderr)
        if isinstance(error, OSError) and error.errno in {errno.ENOSPC, errno.EDQUOT, errno.EIO}:
            raise SystemExit(75) from None
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
