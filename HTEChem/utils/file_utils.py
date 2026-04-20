import os
import time


def safe_create_onedrive_dir(path, retry=3):
    for attempt in range(retry):
        try:
            os.makedirs(path, exist_ok=True)
            test_file = os.path.join(path, '.write_test')
            with open(test_file, 'w', encoding='utf-8') as handle:
                handle.write('test')
            os.remove(test_file)
            return path
        except PermissionError:
            print(f"[Directory Warning] Attempt {attempt + 1} failed due to a permission issue.")
            time.sleep(1.5)
    raise PermissionError(f"Directory is not writable: {path}")
