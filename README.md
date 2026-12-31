# VersaToolbox

[Optional Google sign-in setup](docs/google-sign-in.md)

Welcome to VersaToolbox, your versatile and dynamic toolbox of small yet powerful utilities. This Django-based project is designed to streamline everyday tasks and enhance productivity. If you're a technology enthusiast and interested in collaborating on this project, I'm thrilled to invite you to join me.

## Project Overview

VersaToolbox includes QR Studio, Document Studio, Money Manager, Nutrition
Tracker, Recipe Studio, Telugu Panchangam, Cricket Scores, and Quiz.

## Live Demo

[Hosted VersaToolbox](https://versatoolbox.onrender.com/)

## Technologies Used

- Django
- Python


## Collaboration Invitation

I understand that time constraints can limit individual contributions. That's why I'm excited about the prospect of collaboration. Together, we can expand the capabilities of VersaToolbox and make it even more valuable to the community.

Feel free to reach out if you'd like to collaborate, contribute, or have innovative ideas to share. Your creativity and skills are highly welcome here.

The project is not just about utility but also about community and collaboration. Let's explore the endless possibilities together.

Don't hesitate to ping me if you're interested in joining this exciting journey!


## How to run

### 1. Clone the Repository

Clone the repository and navigate into the project directory:

```bash
git clone https://github.com/satheesh22g/VersaToolbox.git
cd VersaToolbox
```
### 2. Install Poetry (if not already installed)

If Poetry is not installed, follow the official installation guide:

[Poetry Installation Guide](https://python-poetry.org/docs/#installation)

### 3. Install Dependencies

Once Poetry is installed, use it to install the project dependencies:

```bash
poetry install
```

### 4. Apply Database Migrations

After installing the dependencies, run the following command to apply the database migrations:

```bash
```

### 5. Run the Development Server

To start the Django development server, use the following command:

```bash
poetry run python manage.py runserver
```

### 6. Open the App in Your Browser

Now that the server is running, open your web browser and visit:

[http://127.0.0.1:8000/](http://127.0.0.1:8000/)

You should see the VersaToolbox app in your browser.

Before pushing code, please install pre-commit hooks:

```bash
pre-commit install
```
Also run manually to clean the code:
```bash
pre-commit run --all-files
```

![GitHub Repo stars](https://img.shields.io/github/stars/satheesh22g/VersaToolbox?style=social)
![GitHub forks](https://img.shields.io/github/forks/satheesh22g/VersaToolbox?style=social)
![GitHub license](https://img.shields.io/github/license/satheesh22g/VersaToolbox)
![GitHub last commit](https://img.shields.io/github/last-commit/satheesh22g/VersaToolbox)


## Local engineering checks

Use Python 3.11 or 3.12 for the current CI matrix. On Windows and Linux, install
from the Poetry lock with `poetry sync`. See .env.example for shell environment
variables. The example file is documentation and Django does not load it.
Create an administrator with `poetry run python manage.py createsuperuser`.

Run these commands from the repository root:

- `poetry run python manage.py check`
- `poetry run python manage.py makemigrations --check --dry-run`
- `poetry run pytest --cov`
- `poetry run python -m scripts.benchmark`

The benchmark migrates an in-memory SQLite database and uses synthetic data.
PDF text extraction works with selectable text. DOCX conversion requires
Microsoft Word on Windows or macOS. See docs/architecture.md and
docs/modernization-verification.md for file retention and deployment requirements.

Telugu Panchangam at /panchangam/ includes daily and monthly Amanta calendars,
traditional timings, computed festival observances and birth calculations.
See [calculation conventions and validation](docs/panchangam.md).

Document Studio and Image Studio use temporary processing. Download your results
before leaving. For production scratch configuration, automatic expiration and
the cleanup command, see [Studio file privacy](docs/studio-file-privacy.md).

Normal startup requires VERSATOOLBOX_DATABASE_POOLED_URL in the process environment. Use VERSATOOLBOX_DATABASE_DIRECT_URL with `--settings=utility.admin_settings` for authorized migration commands. Pytest uses in-memory SQLite.

See [V1 Phase 1 engineering verification](docs/v1-phase1.md) for benchmark methodology, local PostgreSQL configuration and deployment gates.

The [V1 production readiness runbook](docs/v1-production-readiness.md) describes
the proposed Render and Neon setup, verification, backup, rollback, and active
release blockers.

See [V1.0.0 release notes and deployment runbook](docs/v1.0.0-release.md).
