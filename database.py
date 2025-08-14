import aiosqlite
import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

class DatabaseManager:
    """Database management class using SQLite"""
    
    def __init__(self, db_path: str = 'security_bot.db'):
        self.db_path = db_path
        self.lock = asyncio.Lock()
    
    async def initialize(self):
        """Initialize database tables"""
        async with aiosqlite.connect(self.db_path) as db:
            # Guild configurations
            await db.execute('''
                CREATE TABLE IF NOT EXISTS guild_configs (
                    guild_id INTEGER PRIMARY KEY,
                    config TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # User warnings and infractions
            await db.execute('''
                CREATE TABLE IF NOT EXISTS user_infractions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    user_id INTEGER,
                    moderator_id INTEGER,
                    type TEXT,
                    reason TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP,
                    active BOOLEAN DEFAULT 1
                )
            ''')
            
            # Security events log
            await db.execute('''
                CREATE TABLE IF NOT EXISTS security_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    event_type TEXT,
                    user_id INTEGER,
                    channel_id INTEGER,
                    details TEXT,
                    severity TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Message logs for moderation
            await db.execute('''
                CREATE TABLE IF NOT EXISTS message_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    channel_id INTEGER,
                    message_id INTEGER,
                    user_id INTEGER,
                    content TEXT,
                    attachments TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMP,
                    edited_at TIMESTAMP
                )
            ''')
            
            # User verification status
            await db.execute('''
                CREATE TABLE IF NOT EXISTS user_verification (
                    guild_id INTEGER,
                    user_id INTEGER,
                    verified BOOLEAN DEFAULT 0,
                    verification_method TEXT,
                    verified_at TIMESTAMP,
                    expires_at TIMESTAMP,
                    PRIMARY KEY (guild_id, user_id)
                )
            ''')
            
            # Anti-raid tracking
            await db.execute('''
                CREATE TABLE IF NOT EXISTS raid_tracking (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    user_id INTEGER,
                    join_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    account_age INTEGER,
                    suspicious BOOLEAN DEFAULT 0,
                    action_taken TEXT
                )
            ''')
            
            # Whitelist/Blacklist management
            await db.execute('''
                CREATE TABLE IF NOT EXISTS filter_lists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    list_type TEXT,  -- 'whitelist' or 'blacklist'
                    category TEXT,   -- 'user', 'word', 'domain', 'invite'
                    value TEXT,
                    reason TEXT,
                    added_by INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Security statistics
            await db.execute('''
                CREATE TABLE IF NOT EXISTS security_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    date TEXT,
                    metric TEXT,
                    value INTEGER DEFAULT 0,
                    UNIQUE(guild_id, date, metric)
                )
            ''')
            
            await db.commit()
            logging.info("Database initialized successfully")
    
    async def create_guild_config(self, guild_id: int):
        """Create default configuration for a new guild"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    'INSERT OR IGNORE INTO guild_configs (guild_id, config) VALUES (?, ?)',
                    (guild_id, '{}')
                )
                await db.commit()
    
    async def cleanup_guild_data(self, guild_id: int):
        """Clean up data when bot leaves a guild"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                tables = [
                    'guild_configs', 'user_infractions', 'security_events',
                    'message_logs', 'user_verification', 'raid_tracking',
                    'filter_lists', 'security_stats'
                ]
                
                for table in tables:
                    await db.execute(f'DELETE FROM {table} WHERE guild_id = ?', (guild_id,))
                
                await db.commit()
    
    async def add_infraction(self, guild_id: int, user_id: int, moderator_id: int, 
                           infraction_type: str, reason: str, expires_at: Optional[datetime] = None):
        """Add a user infraction"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    '''INSERT INTO user_infractions 
                       (guild_id, user_id, moderator_id, type, reason, expires_at)
                       VALUES (?, ?, ?, ?, ?, ?)''',
                    (guild_id, user_id, moderator_id, infraction_type, reason, expires_at)
                )
                await db.commit()
    
    async def get_user_infractions(self, guild_id: int, user_id: int, active_only: bool = True) -> List[Dict]:
        """Get user infractions"""
        async with aiosqlite.connect(self.db_path) as db:
            query = '''SELECT * FROM user_infractions 
                      WHERE guild_id = ? AND user_id = ?'''
            params = [guild_id, user_id]
            
            if active_only:
                query += ' AND active = 1 AND (expires_at IS NULL OR expires_at > datetime("now"))'
            
            query += ' ORDER BY created_at DESC'
            
            async with db.execute(query, params) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
    
    async def log_security_event(self, guild_id: int, event_type: str, user_id: Optional[int] = None,
                                channel_id: Optional[int] = None, details: str = '', severity: str = 'info'):
        """Log a security event"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    '''INSERT INTO security_events 
                       (guild_id, event_type, user_id, channel_id, details, severity)
                       VALUES (?, ?, ?, ?, ?, ?)''',
                    (guild_id, event_type, user_id, channel_id, details, severity)
                )
                await db.commit()
    
    async def log_message(self, guild_id: int, channel_id: int, message_id: int,
                         user_id: int, content: str, attachments: str = ''):
        """Log a message for moderation purposes"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    '''INSERT OR REPLACE INTO message_logs 
                       (guild_id, channel_id, message_id, user_id, content, attachments)
                       VALUES (?, ?, ?, ?, ?, ?)''',
                    (guild_id, channel_id, message_id, user_id, content, attachments)
                )
                await db.commit()
    
    async def set_message_deleted(self, message_id: int):
        """Mark a message as deleted"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    'UPDATE message_logs SET deleted_at = datetime("now") WHERE message_id = ?',
                    (message_id,)
                )
                await db.commit()
    
    async def set_user_verified(self, guild_id: int, user_id: int, method: str):
        """Set user as verified"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    '''INSERT OR REPLACE INTO user_verification 
                       (guild_id, user_id, verified, verification_method, verified_at)
                       VALUES (?, ?, 1, ?, datetime("now"))''',
                    (guild_id, user_id, method)
                )
                await db.commit()
    
    async def is_user_verified(self, guild_id: int, user_id: int) -> bool:
        """Check if user is verified"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                'SELECT verified FROM user_verification WHERE guild_id = ? AND user_id = ?',
                (guild_id, user_id)
            ) as cursor:
                result = await cursor.fetchone()
                return bool(result and result[0])
    
    async def track_user_join(self, guild_id: int, user_id: int, account_age: int):
        """Track user join for anti-raid detection"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    '''INSERT INTO raid_tracking 
                       (guild_id, user_id, account_age)
                       VALUES (?, ?, ?)''',
                    (guild_id, user_id, account_age)
                )
                await db.commit()
    
    async def get_recent_joins(self, guild_id: int, minutes: int = 60) -> List[Dict]:
        """Get recent joins for raid detection"""
        cutoff_time = datetime.now() - timedelta(minutes=minutes)
        
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                '''SELECT * FROM raid_tracking 
                   WHERE guild_id = ? AND join_time > ?
                   ORDER BY join_time DESC''',
                (guild_id, cutoff_time)
            ) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]
    
    async def add_filter_entry(self, guild_id: int, list_type: str, category: str,
                              value: str, reason: str, added_by: int):
        """Add entry to whitelist/blacklist"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    '''INSERT OR REPLACE INTO filter_lists 
                       (guild_id, list_type, category, value, reason, added_by)
                       VALUES (?, ?, ?, ?, ?, ?)''',
                    (guild_id, list_type, category, value, reason, added_by)
                )
                await db.commit()
    
    async def remove_filter_entry(self, guild_id: int, list_type: str, category: str, value: str):
        """Remove entry from whitelist/blacklist"""
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    '''DELETE FROM filter_lists 
                       WHERE guild_id = ? AND list_type = ? AND category = ? AND value = ?''',
                    (guild_id, list_type, category, value)
                )
                await db.commit()
    
    async def get_filter_entries(self, guild_id: int, list_type: str, category: str) -> List[str]:
        """Get filter entries"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                'SELECT value FROM filter_lists WHERE guild_id = ? AND list_type = ? AND category = ?',
                (guild_id, list_type, category)
            ) as cursor:
                rows = await cursor.fetchall()
                return [row[0] for row in rows]
    
    async def increment_stat(self, guild_id: int, metric: str, value: int = 1):
        """Increment security statistic"""
        today = datetime.now().strftime('%Y-%m-%d')
        
        async with self.lock:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    '''INSERT INTO security_stats (guild_id, date, metric, value)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(guild_id, date, metric) 
                       DO UPDATE SET value = value + ?''',
                    (guild_id, today, metric, value, value)
                )
                await db.commit()
    
    async def get_stats(self, guild_id: int, days: int = 7) -> Dict[str, List]:
        """Get security statistics"""
        start_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
        
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                '''SELECT date, metric, value FROM security_stats 
                   WHERE guild_id = ? AND date >= ?
                   ORDER BY date DESC''',
                (guild_id, start_date)
            ) as cursor:
                rows = await cursor.fetchall()
                
                stats = {}
                for row in rows:
                    date, metric, value = row
                    if metric not in stats:
                        stats[metric] = []
                    stats[metric].append({'date': date, 'value': value})
                
                return stats
