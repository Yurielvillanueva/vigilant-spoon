import re
import discord
from datetime import datetime, timedelta
from typing import List, Optional, Union
import asyncio

def parse_time(time_str: str) -> Optional[timedelta]:
    """Parse time string into timedelta object"""
    time_regex = re.compile(r'(\d+)([smhdw])')
    matches = time_regex.findall(time_str.lower())
    
    if not matches:
        return None
    
    total_seconds = 0
    for value, unit in matches:
        value = int(value)
        if unit == 's':
            total_seconds += value
        elif unit == 'm':
            total_seconds += value * 60
        elif unit == 'h':
            total_seconds += value * 3600
        elif unit == 'd':
            total_seconds += value * 86400
        elif unit == 'w':
            total_seconds += value * 604800
    
    return timedelta(seconds=total_seconds)

def format_time(seconds: int) -> str:
    """Format seconds into human-readable time string"""
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        minutes = seconds // 60
        seconds = seconds % 60
        return f"{minutes}m {seconds}s" if seconds > 0 else f"{minutes}m"
    elif seconds < 86400:
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        return f"{hours}h {minutes}m" if minutes > 0 else f"{hours}h"
    else:
        days = seconds // 86400
        hours = (seconds % 86400) // 3600
        return f"{days}d {hours}h" if hours > 0 else f"{days}d"

def is_url(text: str) -> bool:
    """Check if text contains a URL"""
    url_pattern = re.compile(
        r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+'
    )
    return bool(url_pattern.search(text))

def extract_urls(text: str) -> List[str]:
    """Extract URLs from text"""
    url_pattern = re.compile(
        r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+'
    )
    return url_pattern.findall(text)

def is_discord_invite(text: str) -> bool:
    """Check if text contains Discord invite"""
    invite_pattern = re.compile(
        r'(?:https?://)?(?:www\.)?(?:discord\.(?:gg|io|me|li)|discordapp\.com/invite)/[a-zA-Z0-9]+',
        re.IGNORECASE
    )
    return bool(invite_pattern.search(text))

def extract_discord_invites(text: str) -> List[str]:
    """Extract Discord invites from text"""
    invite_pattern = re.compile(
        r'(?:https?://)?(?:www\.)?(?:discord\.(?:gg|io|me|li)|discordapp\.com/invite)/([a-zA-Z0-9]+)',
        re.IGNORECASE
    )
    return [match.group(0) for match in invite_pattern.finditer(text)]

def has_excessive_caps(text: str, threshold: float = 0.7) -> bool:
    """Check if text has excessive capital letters"""
    if len(text) < 5:
        return False
    
    caps_count = sum(1 for c in text if c.isupper())
    return (caps_count / len(text)) > threshold

def has_excessive_emojis(text: str, threshold: int = 5) -> bool:
    """Check if text has excessive emojis"""
    emoji_pattern = re.compile(r'<:[^:]+:\d+>|[\U0001F600-\U0001F64F]|[\U0001F300-\U0001F5FF]|[\U0001F680-\U0001F6FF]|[\U0001F1E0-\U0001F1FF]')
    emojis = emoji_pattern.findall(text)
    return len(emojis) > threshold

def contains_zalgo(text: str) -> bool:
    """Check if text contains zalgo/combining characters"""
    combining_chars = sum(1 for char in text if ord(char) in range(0x300, 0x36F))
    return combining_chars > len(text) * 0.3

def get_account_age(user: discord.User) -> int:
    """Get account age in days"""
    return (datetime.utcnow() - user.created_at).days

def create_embed(title: str, description: str, color: int = 0x0099ff, 
                footer: str = None, thumbnail: str = None, 
                fields: List[dict] = None) -> discord.Embed:
    """Create a Discord embed with common formatting"""
    embed = discord.Embed(title=title, description=description, color=color)
    
    if footer:
        embed.set_footer(text=footer)
    
    if thumbnail:
        embed.set_thumbnail(url=thumbnail)
    
    if fields:
        for field in fields:
            embed.add_field(
                name=field.get('name', ''),
                value=field.get('value', ''),
                inline=field.get('inline', False)
            )
    
    embed.timestamp = datetime.utcnow()
    return embed

def create_error_embed(error: str, details: str = None) -> discord.Embed:
    """Create an error embed"""
    embed = discord.Embed(
        title="❌ Error",
        description=error,
        color=0xff0000
    )
    
    if details:
        embed.add_field(name="Details", value=details, inline=False)
    
    return embed

def create_success_embed(message: str, details: str = None) -> discord.Embed:
    """Create a success embed"""
    embed = discord.Embed(
        title="✅ Success",
        description=message,
        color=0x00ff00
    )
    
    if details:
        embed.add_field(name="Details", value=details, inline=False)
    
    return embed

def create_warning_embed(message: str, details: str = None) -> discord.Embed:
    """Create a warning embed"""
    embed = discord.Embed(
        title="⚠️ Warning",
        description=message,
        color=0xffaa00
    )
    
    if details:
        embed.add_field(name="Details", value=details, inline=False)
    
    return embed

async def send_dm(user: discord.User, embed: discord.Embed) -> bool:
    """Send DM to user, return success status"""
    try:
        await user.send(embed=embed)
        return True
    except discord.Forbidden:
        return False

def chunk_text(text: str, max_length: int = 2000) -> List[str]:
    """Split text into chunks that fit Discord message limits"""
    if len(text) <= max_length:
        return [text]
    
    chunks = []
    current_chunk = ""
    
    for line in text.split('\n'):
        if len(current_chunk + line + '\n') > max_length:
            if current_chunk:
                chunks.append(current_chunk.strip())
                current_chunk = ""
            
            # If single line is too long, split it
            while len(line) > max_length:
                chunks.append(line[:max_length])
                line = line[max_length:]
            
            current_chunk = line + '\n'
        else:
            current_chunk += line + '\n'
    
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    return chunks

def get_permissions_string(permissions: discord.Permissions) -> str:
    """Get human-readable permissions string"""
    perms = []
    important_perms = [
        'administrator', 'manage_guild', 'manage_roles', 'manage_channels',
        'manage_messages', 'ban_members', 'kick_members', 'moderate_members'
    ]
    
    for perm in important_perms:
        if getattr(permissions, perm, False):
            perms.append(perm.replace('_', ' ').title())
    
    return ', '.join(perms) if perms else 'No special permissions'

class RateLimiter:
    """Simple rate limiter for commands and actions"""
    
    def __init__(self, max_calls: int, time_window: int):
        self.max_calls = max_calls
        self.time_window = time_window
        self.calls = {}
    
    async def is_rate_limited(self, identifier: Union[int, str]) -> bool:
        """Check if identifier is rate limited"""
        now = datetime.utcnow()
        
        if identifier not in self.calls:
            self.calls[identifier] = []
        
        # Remove old calls outside time window
        self.calls[identifier] = [
            call_time for call_time in self.calls[identifier]
            if (now - call_time).total_seconds() < self.time_window
        ]
        
        # Check if rate limited
        if len(self.calls[identifier]) >= self.max_calls:
            return True
        
        # Add current call
        self.calls[identifier].append(now)
        return False
    
    async def reset(self, identifier: Union[int, str]):
        """Reset rate limit for identifier"""
        if identifier in self.calls:
            del self.calls[identifier]

def sanitize_reason(reason: str, max_length: int = 512) -> str:
    """Sanitize and truncate reason text"""
    if not reason:
        return "No reason provided"
    
    # Remove excessive whitespace
    reason = re.sub(r'\s+', ' ', reason.strip())
    
    # Truncate if too long
    if len(reason) > max_length:
        reason = reason[:max_length-3] + "..."
    
    return reason

async def safe_send(destination, *args, **kwargs) -> Optional[discord.Message]:
    """Safely send message with error handling"""
    try:
        return await destination.send(*args, **kwargs)
    except discord.HTTPException:
        return None
    except discord.Forbidden:
        return None

def format_user(user: discord.User) -> str:
    """Format user for display"""
    return f"{user.display_name} ({user.name}#{user.discriminator})"

def format_member(member: discord.Member) -> str:
    """Format member for display with roles"""
    base = format_user(member)
    if member.top_role.name != "@everyone":
        base += f" - {member.top_role.name}"
    return base
