# Skillflow

**Skillflow** is a self-hosted web app for tracking professional certifications. Log your certs, monitor renewal dates with automatic status alerts, and record continuing education hours — all in one place. Built with Django, designed for IT and security professionals managing multiple active certifications.

## Installation

### Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/) package manager

### Setup

1. Clone the repository and enter the project directory.

2. Install dependencies:
   ```bash
   uv sync
   ```

3. Apply database migrations:
   ```bash
   uv run python manage.py migrate
   ```

4. Create an admin account:
   ```bash
   uv run python manage.py createsuperuser
   ```

5. Start the development server:
   ```bash
   uv run python manage.py runserver
   ```

6. Visit `http://localhost:8000/` in your browser.

### Configuring Social Login (Optional)

Skillflow supports sign-in via Google, Apple, GitHub, and Reddit through [django-allauth](https://docs.allauth.org/). To enable a provider:

1. Register your app with the provider's developer console and obtain a **Client ID** and **Client Secret**.
2. In the Django admin (`/admin/`), go to **Sites** and update `example.com` to your domain (`localhost` for local development).
3. Go to **Social Applications → Add** and enter the credentials for each provider you want to enable.

### Populating the Certification Library

Users can only add certifications that exist in the admin-managed library. To add certifications:

1. Log in to the Django admin (`/admin/`).
2. Add a **Certification Vendor** (e.g., CompTIA, ISC2).
3. Add a **Certification** under that vendor with its renewal period and CE unit requirement.

## Maintenance

### Cleaning Up Unused Uploads

Skillflow removes a certificate from disk when its CE record is deleted or its file is replaced. Versions before this behavior was added left those files behind. The `clean_uploads` command finds and removes them.

| Command | What it does |
|---|---|
| `clean_uploads` | Lists unused files. Changes nothing. |
| `clean_uploads --delete` | Lists unused files, then deletes them once you type `delete`. |
| `clean_uploads --fix-permissions` | Makes the remaining uploads readable only by the app's system user. |

For local development, run it with `uv run python manage.py clean_uploads`.

#### On the production server

These steps assume the server was set up with `deploy/setup.sh`. Deploy the current version first, so that new deletions are already being cleaned up.

1. Log in to the server and open a root shell:
   ```bash
   sudo -i
   ```

2. Define a shortcut that runs the command as the app's user with the production settings. It lasts until you close the shell.
   ```bash
   clean_uploads() {
       sudo -u skillflow bash -c 'cd /var/www/skillflow && set -a && source /etc/skillflow/env && set +a && .venv/bin/python manage.py clean_uploads "$@"' _ "$@"
   }
   ```

3. See what would be removed:
   ```bash
   clean_uploads
   ```
   **Check that the first line says `Database: postgresql (skillflow)`.** If it doesn't, stop: the command is looking at the wrong database, and files that are in use may be listed as unused.

4. Back up the uploads, because deletion can't be undone:
   ```bash
   (umask 077 && tar -czf /root/skillflow-media-backup.tar.gz -C /var/www/skillflow media)
   ```

5. Delete the unused files and restrict permissions on the rest. Type `delete` when asked.
   ```bash
   clean_uploads --delete --fix-permissions
   ```

6. Log in to Skillflow and open one of your own certificates to confirm it still works.

7. Delete the backup. It still contains the private files you just removed.
   ```bash
   rm /root/skillflow-media-backup.tar.gz
   ```

Good to know:

- Files less than 24 hours old are never deleted, in case an upload is still in progress.
- If no CE record has a file, `--delete` stops, because that can mean the wrong database is in use. If the database is correct, add `--allow-all`.
- "Records missing a file" counts CE records whose certificate is no longer on disk. The command doesn't change them.
- The list contains users' file names, which are private. Don't paste it into public issues or chats.
- Other backups, such as server snapshots, may still contain deleted files until they expire.

## License

Copyright (C) 2026 Adam Clements

This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. See [LICENSE.md](LICENSE.md) for the full text.

## AI Attribution
This project was built with AI assistance. Development tools used include: 
- Claude 
- OpenCode 

Human review was applied to all generated code before merging.