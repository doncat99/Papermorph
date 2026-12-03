"""Detached owner of one persisted Studio job."""
import fcntl
import json
import sys
from pathlib import Path

from projects import ProjectStore
from workflow import Workflow


def main(root, pid, job_id, lock_fd, project_fd):
    # The inherited lock keeps a restarting server from misclassifying live work.
    fcntl.flock(lock_fd, fcntl.LOCK_EX)
    fcntl.flock(project_fd, fcntl.LOCK_EX)
    store = ProjectStore(root)
    flow = Workflow(store)
    folder = flow.folder(pid) / 'jobs' / job_id
    state = json.loads((folder / 'snapshot.json').read_text())
    if state['job']['id'] != job_id:
        raise ValueError('Job snapshot mismatch')
    flow.run(pid, state, state['job'].get('feedback', ''))


if __name__ == '__main__':
    main(Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
