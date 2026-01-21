# Teleseerr

A lightweight Telegram bot to search and request movies or TV series on Jellyseerr using TMDB.

## Features

- Telegram-first UX (buttons, no commands required)
- Search movies and TV series via TMDB
- Movie request (one click)
- TV series request:
  - Full series
  - Specific seasons
- Works with Jellyseerr + Radarr + Sonarr
- Docker-ready

## Requirements

- Telegram Bot Token
- TMDB API Key
- Jellyseerr instance with API key
- Docker (recommended)

## Quick start (Docker)

```bash
git clone https://github.com/TONUSER/teleseerr.git
cd teleseerr
cp .env.example .env
docker compose up -d --build
```

## License

MIT
