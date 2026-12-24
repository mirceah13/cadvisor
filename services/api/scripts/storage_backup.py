"""
Copy every stored file out of, or back into, object storage as one tar stream.

Uses the API's own storage settings, so it works the same against MinIO and
any S3-compatible service.

    python scripts/storage_backup.py export > storage.tar
    python scripts/storage_backup.py import < storage.tar      # adds and overwrites, never deletes
    python scripts/storage_backup.py count
"""
import io
import sys
import tarfile

from app.services.storage import StorageService


def export(out) -> int:
    storage = StorageService()
    count = 0
    with tarfile.open(fileobj=out, mode="w|") as tar:
        for item in storage.client.list_objects(storage.bucket_name, recursive=True):
            response = storage.client.get_object(storage.bucket_name, item.object_name)
            try:
                info = tarfile.TarInfo(name=item.object_name)
                info.size = item.size
                info.mtime = int(item.last_modified.timestamp()) if item.last_modified else 0
                tar.addfile(info, response)
            finally:
                response.close()
                response.release_conn()
            count += 1
    return count


def restore(source) -> int:
    storage = StorageService()
    count = 0
    with tarfile.open(fileobj=source, mode="r|") as tar:
        for member in tar:
            # Object keys only: nothing here is ever written to the local disk
            if not member.isfile():
                continue
            data = tar.extractfile(member)
            storage.client.put_object(storage.bucket_name, member.name, data, length=member.size)
            count += 1
    return count


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "export":
        print(f"{export(sys.stdout.buffer)} files exported", file=sys.stderr)
    elif action == "import":
        print(f"{restore(sys.stdin.buffer)} files restored", file=sys.stderr)
    elif action == "count":
        service = StorageService()
        print(sum(1 for _ in service.client.list_objects(service.bucket_name, recursive=True)))
    else:
        sys.exit(__doc__)
