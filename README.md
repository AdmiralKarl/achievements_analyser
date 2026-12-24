# Achievements Analyser

A self-hosted web app that collects the Steam achievements of a group of friends and compares them: who has which achievement, which ones are rare, and what is still open.

**Status:** Version 1.1 is a beta.

## Features

- **Games:** every game the tracked accounts own, with their achievements, the Steam unlock rates and how the achievements are distributed by rarity.
- **Players:** a profile per Steam account with its games, open and rarest achievements, an activity calendar of its unlocks, and a chart of how its average completion developed.
- **Groups and comparisons:** a group's players and games side by side and how its completion developed, or any chosen players compared with each other.
- **Achievements:** missed and open achievements, the rarest ones, recent unlocks and a search across all of them.
- **Background sync:** a task queue fetches the data from the Steam Web API and keeps the accounts up to date on a schedule. It also keeps every change of the Steam unlock rates. Accounts with private game details are recognised and kept apart.
- **Users and roles:** closed sign-up; admins and user managers create the accounts. Only signed-in users see data. Separate roles manage users and the task queue.
- English and German, light and dark mode.

## Tech stack

- **Backend:** Python, Flask with Flask-Security, SQLAlchemy and Alembic on PostgreSQL
- **Background tasks:** Celery with Redis, scheduled by Celery Beat
- **Frontend:** Vue 3 with TypeScript, Vite, Pinia, Bootstrap-Vue-Next and D3
- **Deployment:** Docker Compose, one image for the web app, the workers and the scheduler

## Getting started

- Running it on a server: [docs/deployment.md](docs/deployment.md)
- Development setup and checks: [docs/development.md](docs/development.md)
- Environment variables and the config file: [docs/configuration.md](docs/configuration.md)
- How the code is laid out: [docs/architecture.md](docs/architecture.md), the HTTP API: [docs/api.md](docs/api.md)
- Rules for the code: [docs/conventions.md](docs/conventions.md)

A Steam Web API key is needed to fetch the data.

## License

This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. See [LICENSE](LICENSE).

If you run a modified version as a service, the AGPL requires you to offer its source code to the users of that service.

Game, achievement and profile data are provided by Steam. This project is not affiliated with, operated or endorsed by Valve Corporation.
