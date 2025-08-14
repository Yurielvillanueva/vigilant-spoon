# Overview

This is a comprehensive Discord security bot designed to provide automated moderation, anti-raid protection, verification systems, and content filtering for Discord servers. The bot features a web dashboard for configuration and analytics, multiple protection layers including spam detection and content filtering, and comprehensive logging capabilities. It's built using Python with discord.py and includes a SQLite database for persistent storage of configurations and moderation data.

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Core Architecture
- **Modular Cog System**: The bot uses Discord.py's cog system to organize functionality into separate modules (moderation, verification, antiraid, logging, dashboard)
- **Asynchronous Design**: Built on asyncio for handling concurrent Discord events and database operations
- **Configuration Management**: JSON-based configuration system with per-guild settings stored in SQLite database
- **Event-Driven Architecture**: Responds to Discord events (messages, joins, reactions) with automated moderation actions

## Bot Components
- **Main Bot Class**: Central SecurityBot class that inherits from commands.Bot, manages cogs and database connections
- **Cog-Based Modules**: Separate modules for moderation commands, verification systems, anti-raid protection, event logging, and web dashboard
- **Filter Systems**: Content and spam filtering engines that analyze messages in real-time
- **Background Tasks**: Automated cleanup processes for expired timeouts, old tracking data, and cache management

## Data Storage
- **SQLite Database**: Local database storing guild configurations, user infractions, security events, and verification data
- **In-Memory Caching**: Temporary storage for message history, join tracking, and active timeouts for performance
- **File-Based Configuration**: JSON configuration files for default settings and customizable parameters

## Security Features
- **Multi-Layer Content Filtering**: Profanity filter, link validation, Discord invite detection, and suspicious pattern matching
- **Spam Detection**: Rate limiting, duplicate message detection, excessive caps/emoji filtering, and Zalgo text detection
- **Anti-Raid Protection**: Join rate monitoring, account age verification, automatic lockdown capabilities, and suspicious activity tracking
- **Verification System**: Multiple verification methods (reaction, button, captcha) with configurable roles and timeouts

## Web Dashboard
- **REST API**: HTTP endpoints for bot status, guild management, analytics data, and configuration updates
- **Real-Time Updates**: Auto-refreshing dashboard with live bot statistics and moderation events
- **Guild Management**: Web interface for configuring moderation settings, viewing logs, and managing security features
- **Analytics Display**: Charts and graphs showing security events, moderation actions, and server statistics

# External Dependencies

## Discord Integration
- **Discord.py Library**: Primary library for Discord bot functionality and API interaction
- **Discord Intents**: Requires privileged intents for message content, guild members, and presence data
- **Discord Permissions**: Needs moderation permissions (kick, ban, timeout, manage messages) and channel management

## Web Framework
- **aiohttp**: Asynchronous HTTP server for the web dashboard
- **aiohttp-cors**: CORS support for web API endpoints
- **Bootstrap & Chart.js**: Frontend frameworks for responsive UI and data visualization

## Database & Storage
- **aiosqlite**: Asynchronous SQLite interface for database operations
- **JSON**: Configuration file format for settings storage
- **File System**: Local storage for logs, templates, and static web assets

## Utilities & Libraries
- **asyncio**: Core asynchronous programming support
- **datetime & timedelta**: Time parsing and duration handling
- **re (regex)**: Pattern matching for content filtering and URL detection
- **logging**: Comprehensive logging system for debugging and monitoring
- **typing**: Type hints for better code maintainability