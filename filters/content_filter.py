import re
import discord
from typing import List, Set, Tuple, Optional
from urllib.parse import urlparse
import asyncio
from utils import is_url, extract_urls, is_discord_invite, extract_discord_invites

class ContentFilter:
    """Advanced content filtering system for Discord messages"""
    
    def __init__(self, bot):
        self.bot = bot
        
        # Default blocked words list (can be customized per guild)
        self.default_blocked_words = {
            'spam', 'scam', 'hack', 'cheat', 'exploit', 'bot', 'free', 'nitro',
            'gift', 'giveaway', 'win', 'prize', 'money', 'cash', 'bitcoin',
            'crypto', 'trading', 'investment', 'earn', 'click', 'link'
        }
        
        # Suspicious link patterns
        self.suspicious_patterns = [
            r'bit\.ly',
            r'tinyurl\.com',
            r'short\.link',
            r'discord\.gg',
            r'discordapp\.com/invite',
            r'discord\.io',
            r'discord\.me',
            r'discord\.li',
            r'nitro.*free',
            r'free.*nitro',
            r'steam.*gift',
            r'steam.*free',
            r'csgo.*skin',
            r'valorant.*skin'
        ]
        
        # File extension blacklist
        self.blocked_extensions = {
            '.exe', '.bat', '.cmd', '.com', '.pif', '.scr', '.vbs', '.jar',
            '.zip', '.rar', '.7z', '.tar', '.gz', '.dmg', '.pkg'
        }
        
        # Safe domains whitelist
        self.safe_domains = {
            'youtube.com', 'youtu.be', 'twitch.tv', 'twitter.com', 'github.com',
            'reddit.com', 'imgur.com', 'gyazo.com', 'prntscr.com', 'steam.com',
            'steamcommunity.com', 'wikipedia.org', 'google.com', 'microsoft.com'
        }
    
    async def check_message(self, message: discord.Message) -> Tuple[bool, List[str]]:
        """
        Check if a message violates content policies
        Returns: (should_delete, reasons)
        """
        if message.author.bot:
            return False, []
        
        guild_config = self.bot.config.get_guild_config(message.guild.id)
        content_config = guild_config.get('content_filter', {})
        
        if not content_config.get('enabled', True):
            return False, []
        
        violations = []
        
        # Check profanity filter
        if content_config.get('profanity_filter', True):
            if await self.check_profanity(message, guild_config):
                violations.append("Inappropriate language")
        
        # Check blocked words
        if await self.check_blocked_words(message, guild_config):
            violations.append("Blocked words")
        
        # Check links
        if content_config.get('link_filter', True):
            link_violations = await self.check_links(message, guild_config)
            violations.extend(link_violations)
        
        # Check Discord invites
        if content_config.get('invite_filter', True):
            if await self.check_invites(message, guild_config):
                violations.append("Unauthorized Discord invite")
        
        # Check attachments
        if content_config.get('attachment_filter', True):
            attachment_violations = await self.check_attachments(message, guild_config)
            violations.extend(attachment_violations)
        
        # Check for phishing attempts
        phishing_violations = await self.check_phishing(message)
        violations.extend(phishing_violations)
        
        return len(violations) > 0, violations
    
    async def check_profanity(self, message: discord.Message, guild_config: dict) -> bool:
        """Check for profanity and inappropriate content"""
        content = message.content.lower()
        
        # Basic profanity patterns (can be expanded)
        profanity_patterns = [
            r'\b(f+u+c+k+|s+h+i+t+|b+i+t+c+h+|d+a+m+n+|h+e+l+l+)\b',
            r'\b(a+s+s+h+o+l+e+|b+a+s+t+a+r+d+|c+r+a+p+)\b',
            r'(n+i+g+g+|f+a+g+|r+e+t+a+r+d+)',
            r'k+y+s+',  # "kill yourself"
            r'n+e+c+k+.*y+o+u+r+s+e+l+f+'
        ]
        
        for pattern in profanity_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                return True
        
        return False
    
    async def check_blocked_words(self, message: discord.Message, guild_config: dict) -> bool:
        """Check for guild-specific blocked words"""
        content = message.content.lower()
        
        # Get guild-specific blocked words
        blocked_words = set(self.default_blocked_words)
        custom_blocked = guild_config.get('content_filter', {}).get('blocked_words', [])
        blocked_words.update(word.lower() for word in custom_blocked)
        
        # Check for blocked words
        words = re.findall(r'\b\w+\b', content)
        for word in words:
            if word in blocked_words:
                return True
        
        return False
    
    async def check_links(self, message: discord.Message, guild_config: dict) -> List[str]:
        """Check for suspicious or unauthorized links"""
        violations = []
        
        if not is_url(message.content):
            return violations
        
        urls = extract_urls(message.content)
        allowed_domains = set(self.safe_domains)
        custom_allowed = guild_config.get('content_filter', {}).get('allowed_domains', [])
        allowed_domains.update(custom_allowed)
        
        for url in urls:
            try:
                parsed = urlparse(url)
                domain = parsed.netloc.lower()
                
                # Remove www. prefix
                if domain.startswith('www.'):
                    domain = domain[4:]
                
                # Check if domain is in whitelist
                if domain not in allowed_domains:
                    # Check for suspicious patterns
                    for pattern in self.suspicious_patterns:
                        if re.search(pattern, url, re.IGNORECASE):
                            violations.append(f"Suspicious link detected: {pattern}")
                            break
                    else:
                        # Check if it's a shortener or suspicious domain
                        if await self.is_suspicious_domain(domain):
                            violations.append("Potentially malicious link")
                
            except Exception:
                violations.append("Invalid URL format")
        
        return violations
    
    async def check_invites(self, message: discord.Message, guild_config: dict) -> bool:
        """Check for unauthorized Discord invites"""
        if not is_discord_invite(message.content):
            return False
        
        invites = extract_discord_invites(message.content)
        
        # Check each invite
        for invite_code in invites:
            try:
                # Try to get invite info
                invite = await self.bot.fetch_invite(invite_code)
                
                # Check if it's for the current guild
                if invite.guild.id == message.guild.id:
                    continue  # Allow invites to the same server
                
                # Check whitelist
                whitelist = await self.bot.db.get_filter_entries(
                    message.guild.id, 'whitelist', 'invite'
                )
                
                if invite_code not in whitelist and invite.guild.id not in whitelist:
                    return True
                
            except discord.NotFound:
                # Invalid invite
                return True
            except discord.Forbidden:
                # Can't access invite info, treat as suspicious
                return True
        
        return False
    
    async def check_attachments(self, message: discord.Message, guild_config: dict) -> List[str]:
        """Check message attachments for security risks"""
        violations = []
        
        for attachment in message.attachments:
            filename = attachment.filename.lower()
            
            # Check file extension
            for ext in self.blocked_extensions:
                if filename.endswith(ext):
                    violations.append(f"Blocked file type: {ext}")
                    break
            
            # Check file size (suspicious if too large)
            if attachment.size > 50 * 1024 * 1024:  # 50MB
                violations.append("Suspicious file size")
            
            # Check for executable disguised as image
            if any(filename.endswith(img_ext) for img_ext in ['.jpg', '.png', '.gif', '.jpeg']):
                if attachment.size < 1024:  # Too small for real image
                    violations.append("Suspicious image file")
        
        return violations
    
    async def check_phishing(self, message: discord.Message) -> List[str]:
        """Check for phishing attempts"""
        violations = []
        content = message.content.lower()
        
        # Common phishing keywords
        phishing_patterns = [
            r'verify.*account',
            r'suspended.*account',
            r'click.*here.*verify',
            r'urgent.*action.*required',
            r'limited.*time.*offer',
            r'congratulations.*won',
            r'claim.*prize',
            r'free.*nitro.*gift',
            r'steam.*wallet',
            r'paypal.*gift',
            r'amazon.*gift',
            r'login.*here',
            r'confirm.*identity'
        ]
        
        for pattern in phishing_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                violations.append("Potential phishing attempt")
                break
        
        # Check for fake Discord/Steam/PayPal domains
        fake_domains = [
            r'disc0rd\.',
            r'discrod\.',
            r'stearn\.',
            r'steam-community\.',
            r'payp4l\.',
            r'paypaI\.'  # Capital i instead of l
        ]
        
        for pattern in fake_domains:
            if re.search(pattern, content, re.IGNORECASE):
                violations.append("Fake domain detected")
                break
        
        return violations
    
    async def is_suspicious_domain(self, domain: str) -> bool:
        """Check if a domain is suspicious"""
        # Check for common suspicious patterns
        suspicious_indicators = [
            len(domain) > 50,  # Very long domain
            domain.count('-') > 3,  # Too many hyphens
            domain.count('.') > 3,  # Too many subdomains
            re.search(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}', domain),  # IP address
            any(char in domain for char in ['_', '@', '+']),  # Unusual characters
        ]
        
        return any(suspicious_indicators)
    
    async def get_filter_action(self, message: discord.Message, violations: List[str]) -> str:
        """Determine what action to take based on violations"""
        guild_config = self.bot.config.get_guild_config(message.guild.id)
        
        # Check violation severity
        high_severity = any(
            violation in ['Potential phishing attempt', 'Fake domain detected', 'Potentially malicious link']
            for violation in violations
        )
        
        if high_severity:
            return 'delete_and_warn'
        elif len(violations) >= 3:
            return 'delete_and_warn'
        elif len(violations) >= 2:
            return 'delete'
        else:
            return 'warn'
    
    async def log_violation(self, message: discord.Message, violations: List[str], action: str):
        """Log content filter violation"""
        details = f"Violations: {', '.join(violations)}. Action: {action}"
        
        await self.bot.db.log_security_event(
            message.guild.id,
            'content_filter_violation',
            message.author.id,
            channel_id=message.channel.id,
            details=details,
            severity='medium' if action == 'delete_and_warn' else 'low'
        )
        
        # Update stats
        await self.bot.db.increment_stat(message.guild.id, 'content_violations')
