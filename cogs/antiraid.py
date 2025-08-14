import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
from typing import List, Dict
import asyncio
from utils import create_embed, create_error_embed, create_success_embed, get_account_age

class AntiRaid(commands.Cog):
    """Anti-raid protection system"""
    
    def __init__(self, bot):
        self.bot = bot
        self.lockdowns = {}
        self.suspicious_joins = {}
        self.join_tracking = {}
        
    @commands.Cog.listener()
    async def on_ready(self):
        """Start background tasks"""
        self.bot.loop.create_task(self.cleanup_tracking_data())
        self.bot.loop.create_task(self.monitor_lockdowns())
    
    async def cleanup_tracking_data(self):
        """Clean up old tracking data"""
        while not self.bot.is_closed():
            try:
                cutoff = datetime.utcnow() - timedelta(hours=1)
                
                # Clean up join tracking
                for guild_id in list(self.join_tracking.keys()):
                    self.join_tracking[guild_id] = [
                        join_data for join_data in self.join_tracking[guild_id]
                        if join_data['timestamp'] > cutoff
                    ]
                    
                    if not self.join_tracking[guild_id]:
                        del self.join_tracking[guild_id]
                
                await asyncio.sleep(300)  # Clean every 5 minutes
            except Exception as e:
                print(f"Error in cleanup_tracking_data: {e}")
                await asyncio.sleep(300)
    
    async def monitor_lockdowns(self):
        """Monitor and lift lockdowns"""
        while not self.bot.is_closed():
            try:
                now = datetime.utcnow()
                expired_lockdowns = []
                
                for guild_id, lockdown_data in self.lockdowns.items():
                    if now >= lockdown_data['expires']:
                        expired_lockdowns.append(guild_id)
                
                for guild_id in expired_lockdowns:
                    await self.lift_lockdown(guild_id)
                
                await asyncio.sleep(60)  # Check every minute
            except Exception as e:
                print(f"Error in monitor_lockdowns: {e}")
                await asyncio.sleep(60)
    
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Monitor member joins for raid detection"""
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        antiraid_config = guild_config.get('antiraid', {})
        
        if not antiraid_config.get('enabled', True):
            return
        
        # Skip if server is locked down
        if member.guild.id in self.lockdowns:
            await self.handle_lockdown_join(member)
            return
        
        # Track the join
        await self.track_join(member)
        
        # Analyze for raid patterns
        if await self.detect_raid(member.guild):
            await self.trigger_raid_protection(member.guild)
    
    async def track_join(self, member: discord.Member):
        """Track member join for analysis"""
        guild_id = member.guild.id
        account_age = get_account_age(member)
        
        # Add to database
        await self.bot.db.track_user_join(guild_id, member.id, account_age)
        
        # Add to in-memory tracking
        if guild_id not in self.join_tracking:
            self.join_tracking[guild_id] = []
        
        join_data = {
            'user_id': member.id,
            'timestamp': datetime.utcnow(),
            'account_age': account_age,
            'created_at': member.created_at
        }
        
        self.join_tracking[guild_id].append(join_data)
        
        # Log security event for suspicious accounts
        guild_config = self.bot.config.get_guild_config(guild_id)
        account_age_threshold = guild_config.get('antiraid', {}).get('account_age_threshold', 7)
        
        if account_age < account_age_threshold:
            await self.bot.db.log_security_event(
                guild_id, 'suspicious_join', member.id,
                details=f"New account (age: {account_age} days)",
                severity='medium'
            )
    
    async def detect_raid(self, guild: discord.Guild) -> bool:
        """Detect if a raid is happening"""
        guild_config = self.bot.config.get_guild_config(guild.id)
        antiraid_config = guild_config.get('antiraid', {})
        
        join_threshold = antiraid_config.get('join_threshold', 10)
        time_window = antiraid_config.get('time_window', 60)
        account_age_threshold = antiraid_config.get('account_age_threshold', 7)
        
        # Get recent joins from database
        recent_joins = await self.bot.db.get_recent_joins(guild.id, time_window // 60)
        
        if len(recent_joins) < join_threshold:
            return False
        
        # Analyze join patterns
        new_accounts = sum(1 for join in recent_joins if join['account_age'] < account_age_threshold)
        
        # Consider it a raid if:
        # 1. Too many joins in short time
        # 2. High percentage of new accounts
        if len(recent_joins) >= join_threshold and new_accounts / len(recent_joins) > 0.7:
            return True
        
        return False
    
    async def trigger_raid_protection(self, guild: discord.Guild):
        """Trigger anti-raid protection measures"""
        guild_config = self.bot.config.get_guild_config(guild.id)
        antiraid_config = guild_config.get('antiraid', {})
        
        # Log raid detection
        await self.bot.db.log_security_event(
            guild.id, 'raid_detected', 
            details="Automated raid detection triggered",
            severity='critical'
        )
        
        # Start lockdown
        lockdown_duration = antiraid_config.get('lockdown_duration', 300)
        await self.initiate_lockdown(guild, lockdown_duration, "Automated raid protection")
        
        # Notify administrators
        await self.notify_admins(guild, "🚨 Raid Detected!", 
                               "Anti-raid protection has been automatically activated.")
        
        # Auto-ban suspicious users if enabled
        if antiraid_config.get('auto_ban', False):
            await self.auto_ban_suspicious_users(guild)
        
        # Update stats
        await self.bot.db.increment_stat(guild.id, 'raids_detected')
    
    async def initiate_lockdown(self, guild: discord.Guild, duration: int, reason: str):
        """Initiate server lockdown"""
        expires_at = datetime.utcnow() + timedelta(seconds=duration)
        
        self.lockdowns[guild.id] = {
            'expires': expires_at,
            'reason': reason,
            'started_at': datetime.utcnow()
        }
        
        # Try to restrict @everyone permissions
        try:
            everyone_role = guild.default_role
            await everyone_role.edit(permissions=discord.Permissions.none(), 
                                   reason=f"Lockdown: {reason}")
        except discord.Forbidden:
            pass
        
        # Log lockdown
        await self.bot.db.log_security_event(
            guild.id, 'lockdown_initiated',
            details=f"Duration: {duration}s, Reason: {reason}",
            severity='critical'
        )
        
        # Update stats
        await self.bot.db.increment_stat(guild.id, 'lockdowns_initiated')
    
    async def lift_lockdown(self, guild_id: int):
        """Lift server lockdown"""
        if guild_id not in self.lockdowns:
            return
        
        guild = self.bot.get_guild(guild_id)
        if not guild:
            del self.lockdowns[guild_id]
            return
        
        # Restore @everyone permissions
        try:
            everyone_role = guild.default_role
            await everyone_role.edit(permissions=discord.Permissions.general(), 
                                   reason="Lockdown lifted")
        except discord.Forbidden:
            pass
        
        # Clean up lockdown data
        del self.lockdowns[guild_id]
        
        # Log lockdown lift
        await self.bot.db.log_security_event(
            guild_id, 'lockdown_lifted',
            details="Automatic lockdown expiration",
            severity='medium'
        )
        
        # Notify admins
        await self.notify_admins(guild, "🔓 Lockdown Lifted", 
                               "The automatic lockdown has been lifted.")
    
    async def handle_lockdown_join(self, member: discord.Member):
        """Handle user joining during lockdown"""
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        antiraid_config = guild_config.get('antiraid', {})
        
        account_age = get_account_age(member)
        account_age_threshold = antiraid_config.get('account_age_threshold', 7)
        
        # Auto-kick suspicious users during lockdown
        if account_age < account_age_threshold:
            try:
                await member.kick(reason="Lockdown: Suspicious account age")
                
                await self.bot.db.log_security_event(
                    member.guild.id, 'lockdown_kick', member.id,
                    details=f"Account age: {account_age} days",
                    severity='high'
                )
                
                # Update stats
                await self.bot.db.increment_stat(member.guild.id, 'lockdown_kicks')
                
            except discord.Forbidden:
                pass
    
    async def auto_ban_suspicious_users(self, guild: discord.Guild):
        """Auto-ban suspicious users during raid"""
        guild_config = self.bot.config.get_guild_config(guild.id)
        account_age_threshold = guild_config.get('antiraid', {}).get('account_age_threshold', 7)
        
        # Get recent joins
        recent_joins = await self.bot.db.get_recent_joins(guild.id, 10)  # Last 10 minutes
        
        banned_count = 0
        for join_data in recent_joins:
            if join_data['account_age'] < account_age_threshold:
                try:
                    user = guild.get_member(join_data['user_id'])
                    if user:
                        await user.ban(reason="Auto-ban: Raid protection", delete_message_days=1)
                        banned_count += 1
                        
                        await self.bot.db.log_security_event(
                            guild.id, 'auto_ban', user.id,
                            details=f"Raid protection auto-ban",
                            severity='high'
                        )
                except discord.Forbidden:
                    continue
        
        if banned_count > 0:
            await self.bot.db.increment_stat(guild.id, 'auto_bans', banned_count)
            await self.notify_admins(guild, "🔨 Auto-Ban Report", 
                                   f"Automatically banned {banned_count} suspicious users.")
    
    async def notify_admins(self, guild: discord.Guild, title: str, description: str):
        """Notify administrators of security events"""
        guild_config = self.bot.config.get_guild_config(guild.id)
        
        # Try to find admin users
        admin_roles = guild_config.get('permissions', {}).get('admin_roles', [])
        
        embed = create_embed(title, description, color=0xff0000)
        embed.add_field(
            name="Server", 
            value=f"{guild.name} (ID: {guild.id})", 
            inline=False
        )
        embed.add_field(
            name="Timestamp", 
            value=f"<t:{int(datetime.utcnow().timestamp())}:F>", 
            inline=False
        )
        
        # Try to send to system channel or find a suitable channel
        channels_to_try = []
        
        if guild.system_channel:
            channels_to_try.append(guild.system_channel)
        
        # Find admin/mod channels
        for channel in guild.text_channels:
            if any(word in channel.name.lower() for word in ['admin', 'mod', 'staff', 'security']):
                channels_to_try.append(channel)
        
        # Send notification
        for channel in channels_to_try[:3]:  # Try up to 3 channels
            try:
                await channel.send(embed=embed)
                break
            except discord.Forbidden:
                continue
    
    @app_commands.command(name="lockdown", description="Manually initiate server lockdown")
    @app_commands.describe(
        duration="Lockdown duration (e.g., 5m, 1h)",
        reason="Reason for lockdown"
    )
    async def manual_lockdown(self, interaction: discord.Interaction, duration: str, 
                             reason: str = "Manual lockdown"):
        """Manually initiate lockdown"""
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                embed=create_error_embed("You need administrator permissions to use this command."),
                ephemeral=True
            )
        
        # Parse duration
        from utils import parse_time
        time_delta = parse_time(duration)
        if not time_delta:
            return await interaction.response.send_message(
                embed=create_error_embed("Invalid duration format. Use formats like: 5m, 1h, 2d"),
                ephemeral=True
            )
        
        duration_seconds = int(time_delta.total_seconds())
        
        await self.initiate_lockdown(interaction.guild, duration_seconds, reason)
        
        embed = create_success_embed(
            "🔒 Lockdown Initiated",
            f"Server has been locked down for {duration}.",
            f"Reason: {reason}"
        )
        
        await interaction.response.send_message(embed=embed)
    
    @app_commands.command(name="unlock", description="Lift server lockdown")
    async def unlock(self, interaction: discord.Interaction):
        """Lift server lockdown"""
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                embed=create_error_embed("You need administrator permissions to use this command."),
                ephemeral=True
            )
        
        if interaction.guild.id not in self.lockdowns:
            return await interaction.response.send_message(
                embed=create_error_embed("Server is not currently locked down."),
                ephemeral=True
            )
        
        await self.lift_lockdown(interaction.guild.id)
        
        await interaction.response.send_message(
            embed=create_success_embed("🔓 Lockdown Lifted", "Server lockdown has been manually lifted.")
        )
    
    @app_commands.command(name="antiraid_config", description="Configure anti-raid settings")
    @app_commands.describe(
        enabled="Enable or disable anti-raid protection",
        join_threshold="Number of joins to trigger protection",
        time_window="Time window in seconds",
        account_age_threshold="Suspicious account age threshold in days",
        lockdown_duration="Auto-lockdown duration in seconds",
        auto_ban="Automatically ban suspicious users"
    )
    async def antiraid_config(self, interaction: discord.Interaction, enabled: bool = None,
                             join_threshold: int = None, time_window: int = None,
                             account_age_threshold: int = None, lockdown_duration: int = None,
                             auto_ban: bool = None):
        """Configure anti-raid settings"""
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                embed=create_error_embed("You need administrator permissions to use this command."),
                ephemeral=True
            )
        
        # Update configuration
        updates = {}
        
        if enabled is not None:
            updates['antiraid.enabled'] = enabled
        if join_threshold is not None:
            updates['antiraid.join_threshold'] = max(1, join_threshold)
        if time_window is not None:
            updates['antiraid.time_window'] = max(30, time_window)
        if account_age_threshold is not None:
            updates['antiraid.account_age_threshold'] = max(0, account_age_threshold)
        if lockdown_duration is not None:
            updates['antiraid.lockdown_duration'] = max(60, lockdown_duration)
        if auto_ban is not None:
            updates['antiraid.auto_ban'] = auto_ban
        
        for key, value in updates.items():
            self.bot.config.update_guild_config(interaction.guild.id, key, value)
        
        # Get current config
        guild_config = self.bot.config.get_guild_config(interaction.guild.id)
        antiraid_config = guild_config.get('antiraid', {})
        
        embed = create_success_embed(
            "🛡️ Anti-Raid Configuration Updated",
            "Anti-raid settings have been updated."
        )
        
        embed.add_field(
            name="Current Settings",
            value=f"**Enabled:** {antiraid_config.get('enabled', True)}\n"
                  f"**Join Threshold:** {antiraid_config.get('join_threshold', 10)}\n"
                  f"**Time Window:** {antiraid_config.get('time_window', 60)}s\n"
                  f"**Account Age Threshold:** {antiraid_config.get('account_age_threshold', 7)} days\n"
                  f"**Lockdown Duration:** {antiraid_config.get('lockdown_duration', 300)}s\n"
                  f"**Auto-Ban:** {antiraid_config.get('auto_ban', False)}",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed)
    
    @app_commands.command(name="raid_status", description="Check current raid protection status")
    async def raid_status(self, interaction: discord.Interaction):
        """Check raid protection status"""
        guild_config = self.bot.config.get_guild_config(interaction.guild.id)
        antiraid_config = guild_config.get('antiraid', {})
        
        embed = create_embed(
            "🛡️ Raid Protection Status",
            f"Current status for {interaction.guild.name}",
            color=0x00aaff
        )
        
        # Basic status
        embed.add_field(
            name="Protection Status",
            value="🟢 Active" if antiraid_config.get('enabled', True) else "🔴 Disabled",
            inline=True
        )
        
        # Lockdown status
        if interaction.guild.id in self.lockdowns:
            lockdown_data = self.lockdowns[interaction.guild.id]
            time_left = (lockdown_data['expires'] - datetime.utcnow()).total_seconds()
            embed.add_field(
                name="Lockdown Status",
                value=f"🔒 Active ({int(time_left)}s remaining)",
                inline=True
            )
        else:
            embed.add_field(
                name="Lockdown Status",
                value="🔓 Not active",
                inline=True
            )
        
        # Recent activity
        recent_joins = await self.bot.db.get_recent_joins(interaction.guild.id, 60)
        embed.add_field(
            name="Recent Joins (1h)",
            value=str(len(recent_joins)),
            inline=True
        )
        
        # Configuration
        embed.add_field(
            name="Settings",
            value=f"Join Threshold: {antiraid_config.get('join_threshold', 10)}\n"
                  f"Time Window: {antiraid_config.get('time_window', 60)}s\n"
                  f"Account Age Threshold: {antiraid_config.get('account_age_threshold', 7)} days",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed)

async def setup(bot):
    await bot.add_cog(AntiRaid(bot))
