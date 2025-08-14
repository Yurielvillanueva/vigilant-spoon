import discord
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
from collections import defaultdict, deque
import re
from utils import has_excessive_caps, has_excessive_emojis, contains_zalgo

class SpamFilter:
    """Advanced spam detection and prevention system"""
    
    def __init__(self, bot):
        self.bot = bot
        self.user_message_history = defaultdict(lambda: deque(maxlen=20))
        self.user_warnings = defaultdict(int)
        self.user_timeouts = {}
        
        # Cleanup task
        self.cleanup_task = None
    
    def start_cleanup_task(self):
        """Start the cleanup task for old data"""
        if self.cleanup_task is None:
            self.cleanup_task = asyncio.create_task(self.cleanup_old_data())
    
    async def cleanup_old_data(self):
        """Clean up old message history and warnings"""
        while True:
            try:
                cutoff_time = datetime.utcnow() - timedelta(minutes=30)
                
                # Clean message history
                for user_id in list(self.user_message_history.keys()):
                    messages = self.user_message_history[user_id]
                    # Remove messages older than 30 minutes
                    while messages and messages[0]['timestamp'] < cutoff_time:
                        messages.popleft()
                    
                    # Remove user if no recent messages
                    if not messages:
                        del self.user_message_history[user_id]
                
                # Clean warnings (reset after 1 hour)
                warning_cutoff = datetime.utcnow() - timedelta(hours=1)
                for user_id in list(self.user_warnings.keys()):
                    if user_id not in self.user_message_history:
                        del self.user_warnings[user_id]
                
                # Clean expired timeouts
                expired_timeouts = [
                    user_id for user_id, expires in self.user_timeouts.items()
                    if datetime.utcnow() > expires
                ]
                for user_id in expired_timeouts:
                    del self.user_timeouts[user_id]
                
                await asyncio.sleep(300)  # Clean every 5 minutes
                
            except Exception as e:
                print(f"Error in spam filter cleanup: {e}")
                await asyncio.sleep(300)
    
    async def check_message(self, message: discord.Message) -> Tuple[bool, List[str]]:
        """
        Check if a message is spam
        Returns: (is_spam, reasons)
        """
        if message.author.bot:
            return False, []
        
        guild_config = self.bot.config.get_guild_config(message.guild.id)
        spam_config = guild_config.get('spam_filter', {})
        
        if not spam_config.get('enabled', True):
            return False, []
        
        # Check if user is currently timed out
        if message.author.id in self.user_timeouts:
            if datetime.utcnow() < self.user_timeouts[message.author.id]:
                return True, ["User is timed out for spam"]
        
        spam_reasons = []
        
        # Add message to history
        await self.add_message_to_history(message)
        
        # Check various spam patterns
        if await self.check_message_frequency(message, spam_config):
            spam_reasons.append("Message frequency too high")
        
        if await self.check_duplicate_messages(message, spam_config):
            spam_reasons.append("Duplicate messages")
        
        if await self.check_excessive_caps(message, spam_config):
            spam_reasons.append("Excessive capital letters")
        
        if await self.check_excessive_emojis(message, spam_config):
            spam_reasons.append("Excessive emojis")
        
        if await self.check_mention_spam(message, spam_config):
            spam_reasons.append("Mention spam")
        
        if await self.check_channel_spam(message, spam_config):
            spam_reasons.append("Channel spam")
        
        if await self.check_zalgo_text(message):
            spam_reasons.append("Zalgo/combining characters")
        
        if await self.check_repeated_characters(message):
            spam_reasons.append("Repeated characters")
        
        if await self.check_message_length(message):
            spam_reasons.append("Message too long")
        
        return len(spam_reasons) > 0, spam_reasons
    
    async def add_message_to_history(self, message: discord.Message):
        """Add message to user's history for analysis"""
        user_history = self.user_message_history[message.author.id]
        
        message_data = {
            'timestamp': datetime.utcnow(),
            'content': message.content,
            'channel_id': message.channel.id,
            'guild_id': message.guild.id,
            'message_id': message.id,
            'mentions': len(message.mentions),
            'attachments': len(message.attachments)
        }
        
        user_history.append(message_data)
    
    async def check_message_frequency(self, message: discord.Message, config: dict) -> bool:
        """Check if user is sending messages too frequently"""
        threshold = config.get('message_threshold', 5)
        time_window = config.get('time_window', 10)
        
        user_history = self.user_message_history[message.author.id]
        cutoff_time = datetime.utcnow() - timedelta(seconds=time_window)
        
        recent_messages = [
            msg for msg in user_history 
            if msg['timestamp'] > cutoff_time and msg['guild_id'] == message.guild.id
        ]
        
        return len(recent_messages) > threshold
    
    async def check_duplicate_messages(self, message: discord.Message, config: dict) -> bool:
        """Check for duplicate or near-duplicate messages"""
        threshold = config.get('duplicate_threshold', 3)
        
        user_history = self.user_message_history[message.author.id]
        cutoff_time = datetime.utcnow() - timedelta(minutes=5)
        
        recent_messages = [
            msg for msg in user_history 
            if msg['timestamp'] > cutoff_time and msg['guild_id'] == message.guild.id
        ]
        
        current_content = message.content.lower().strip()
        if len(current_content) < 3:  # Ignore very short messages
            return False
        
        # Count similar messages
        similar_count = 0
        for msg in recent_messages:
            msg_content = msg['content'].lower().strip()
            
            # Exact match
            if msg_content == current_content:
                similar_count += 1
            # Similar content (simple similarity check)
            elif len(msg_content) > 5 and self.calculate_similarity(current_content, msg_content) > 0.8:
                similar_count += 1
        
        return similar_count >= threshold
    
    def calculate_similarity(self, str1: str, str2: str) -> float:
        """Calculate simple similarity between two strings"""
        if not str1 or not str2:
            return 0.0
        
        # Simple character-based similarity
        set1 = set(str1)
        set2 = set(str2)
        intersection = len(set1.intersection(set2))
        union = len(set1.union(set2))
        
        return intersection / union if union > 0 else 0.0
    
    async def check_excessive_caps(self, message: discord.Message, config: dict) -> bool:
        """Check for excessive capital letters"""
        threshold = config.get('caps_threshold', 0.7)
        return has_excessive_caps(message.content, threshold)
    
    async def check_excessive_emojis(self, message: discord.Message, config: dict) -> bool:
        """Check for excessive emojis"""
        threshold = config.get('emoji_threshold', 10)
        return has_excessive_emojis(message.content, threshold)
    
    async def check_mention_spam(self, message: discord.Message, config: dict) -> bool:
        """Check for mention spam"""
        # Too many mentions in a single message
        if len(message.mentions) > 5:
            return True
        
        # Everyone/here mentions (very strict)
        if message.mention_everyone:
            return True
        
        # Check mention frequency across recent messages
        user_history = self.user_message_history[message.author.id]
        cutoff_time = datetime.utcnow() - timedelta(minutes=2)
        
        recent_mentions = sum(
            msg['mentions'] for msg in user_history
            if msg['timestamp'] > cutoff_time and msg['guild_id'] == message.guild.id
        )
        
        return recent_mentions > 10
    
    async def check_channel_spam(self, message: discord.Message, config: dict) -> bool:
        """Check if user is spamming across multiple channels"""
        user_history = self.user_message_history[message.author.id]
        cutoff_time = datetime.utcnow() - timedelta(minutes=2)
        
        recent_channels = set(
            msg['channel_id'] for msg in user_history
            if msg['timestamp'] > cutoff_time and msg['guild_id'] == message.guild.id
        )
        
        # Posting in more than 5 channels in 2 minutes is suspicious
        return len(recent_channels) > 5
    
    async def check_zalgo_text(self, message: discord.Message) -> bool:
        """Check for zalgo text (combining characters)"""
        return contains_zalgo(message.content)
    
    async def check_repeated_characters(self, message: discord.Message) -> bool:
        """Check for repeated characters (e.g., aaaaaaa, hehehehehe)"""
        content = message.content
        
        # Check for repeated characters
        if re.search(r'(.)\1{6,}', content):  # Same character 7+ times
            return True
        
        # Check for repeated patterns
        if re.search(r'(.{2,})\1{3,}', content):  # Pattern repeated 4+ times
            return True
        
        return False
    
    async def check_message_length(self, message: discord.Message) -> bool:
        """Check for excessively long messages"""
        # Discord's limit is 2000, but we'll flag very long messages
        return len(message.content) > 1500
    
    async def get_spam_action(self, message: discord.Message, reasons: List[str]) -> str:
        """Determine what action to take based on spam detection"""
        user_id = message.author.id
        
        # Increment warning count
        self.user_warnings[user_id] += 1
        warning_count = self.user_warnings[user_id]
        
        # Check severity
        high_severity_reasons = [
            "Zalgo/combining characters",
            "Message too long",
            "Mention spam"
        ]
        
        is_high_severity = any(reason in high_severity_reasons for reason in reasons)
        
        # Escalation based on warning count and severity
        if warning_count >= 5 or is_high_severity:
            return 'timeout'
        elif warning_count >= 3:
            return 'delete_and_warn'
        elif warning_count >= 2:
            return 'delete'
        else:
            return 'warn'
    
    async def apply_timeout(self, user_id: int, duration_minutes: int = 10):
        """Apply spam timeout to user"""
        expires_at = datetime.utcnow() + timedelta(minutes=duration_minutes)
        self.user_timeouts[user_id] = expires_at
    
    async def get_user_spam_score(self, user_id: int) -> int:
        """Get current spam score for user"""
        return self.user_warnings.get(user_id, 0)
    
    async def reset_user_warnings(self, user_id: int):
        """Reset warnings for a user"""
        if user_id in self.user_warnings:
            del self.user_warnings[user_id]
        if user_id in self.user_timeouts:
            del self.user_timeouts[user_id]
    
    async def log_spam_detection(self, message: discord.Message, reasons: List[str], action: str):
        """Log spam detection event"""
        details = f"Reasons: {', '.join(reasons)}. Action: {action}. Warning count: {self.user_warnings[message.author.id]}"
        
        await self.bot.db.log_security_event(
            message.guild.id,
            'spam_detected',
            message.author.id,
            channel_id=message.channel.id,
            details=details,
            severity='medium' if action == 'timeout' else 'low'
        )
        
        # Update stats
        await self.bot.db.increment_stat(message.guild.id, 'spam_detections')
    
    def stop_cleanup_task(self):
        """Stop the cleanup task"""
        if self.cleanup_task:
            self.cleanup_task.cancel()
            self.cleanup_task = None
