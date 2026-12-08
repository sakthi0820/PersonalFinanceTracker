"""Automated local backup script exporting user ZIP archive into instance/backups."""

from datetime import datetime
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app
from app.models import User
from app.services.backup_service import create_user_backup_zip


def main() -> None:
    app = create_app()
    with app.app_context():
        backup_dir = Path(app.config["BACKUP_FOLDER"])
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        for user in User.query.all():
            data = create_user_backup_zip(user)
            out_file = backup_dir / f"backup_{user.username}_{stamp}.zip"
            out_file.write_bytes(data)
            print(f"[backup_db] Wrote {out_file} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
