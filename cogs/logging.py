import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime
import json
from typing import Optional
from utils import create_embed, create_error_embed, create_success_embed, format_user

class Logging(commands.Cog):
    """Comprehensive logging system for server events"""
    
    def __init__(self, bot):
        self.bot = bot
        self.message_cache = {}  # Cache for message edits
    
    def get_log_channel(self, guild: discord.Guild) -> Optional[discord.TextChannel]:
        """Get the configured log channel for a guild"""
        guild_config = self.bot.config.get_guild_config(guild.id)
        log_channel_id = guild_config.get('logging', {}).get('log_channel')
        
        if log_channel_id:
            return guild.get_channel(log_channel_id)
        return None
    
    async def send_log(self, guild: discord.Guild, embed: discord.Embed):
        """Send a log message to the configured channel"""
        log_channel = self.get_log_channel(guild)
        if log_channel:
            try:
                await log_channel.send(embed=embed)
            except discord.Forbidden:
                pass
    
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Cache messages for edit/delete logging"""
        if message.author.bot or not message.guild:
            return
        
        guild_config = self.bot.config.get_guild_config(message.guild.id)
        if not guild_config.get('logging', {}).get('enabled', True):
            return
        
        # Cache message for potential edits
        self.message_cache[message.id] = {
            'content': message.content,
            'attachments': [att.url for att in message.attachments],
            'embeds': len(message.embeds),
            'author': message.author,
            'channel': message.channel,
            'created_at': message.created_at
        }
        
        # Store in database
        await self.bot.db.log_message(
            message.guild.id,
            message.channel.id,
            message.id,
            message.author.id,
            message.content,
            json.dumps([att.url for att in message.attachments])
        )
    
    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        """Log message deletions"""
        if message.author.bot or not message.guild:
            return
        
        guild_config = self.bot.config.get_guild_config(message.guild.id)
        if not guild_config.get('logging', {}).get('log_deletions', True):
            return
        
        # Update database
        await self.bot.db.set_message_deleted(message.id)
        
        # Create log embed
        embed = discord.Embed(
            title="🗑️ Message Deleted",
            color=0xff4444,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="Author", value=format_user(message.author), inline=True)
        embed.add_field(name="Channel", value=message.channel.mention, inline=True)
        embed.add_field(name="Message ID", value=str(message.id), inline=True)
        
        if message.content:
            # Truncate long messages
            content = message.content
            if len(content) > 1024:
                content = content[:1021] + "..."
            embed.add_field(name="Content", value=f"```{content}```", inline=False)
        
        if message.attachments:
            attachment_urls = "\n".join([att.url for att in message.attachments])
            if len(attachment_urls) > 1024:
                attachment_urls = attachment_urls[:1021] + "..."
            embed.add_field(name="Attachments", value=attachment_urls, inline=False)
        
        embed.set_footer(text=f"User ID: {message.author.id}")
        
        await self.send_log(message.guild, embed)
        
        # Log security event for bulk deletions
        await self.bot.db.log_security_event(
            message.guild.id, 'message_deleted', message.author.id,
            channel_id=message.channel.id,
            details=f"Message ID: {message.id}"
        )
    
    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        """Log message edits"""
        if before.author.bot or not before.guild or before.content == after.content:
            return
        
        guild_config = self.bot.config.get_guild_config(before.guild.id)
        if not guild_config.get('logging', {}).get('log_edits', True):
            return
        
        # Create log embed
        embed = discord.Embed(
            title="✏️ Message Edited",
            color=0xffaa00,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="Author", value=format_user(before.author), inline=True)
        embed.add_field(name="Channel", value=before.channel.mention, inline=True)
        embed.add_field(name="Message ID", value=str(before.id), inline=True)
        
        # Before content
        if before.content:
            content_before = before.content
            if len(content_before) > 512:
                content_before = content_before[:509] + "..."
            embed.add_field(name="Before", value=f"```{content_before}```", inline=False)
        
        # After content
        if after.content:
            content_after = after.content
            if len(content_after) > 512:
                content_after = content_after[:509] + "..."
            embed.add_field(name="After", value=f"```{content_after}```", inline=False)
        
        embed.add_field(name="Jump to Message", value=f"[Click here]({after.jump_url})", inline=True)
        embed.set_footer(text=f"User ID: {before.author.id}")
        
        await self.send_log(before.guild, embed)
    
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Log member joins"""
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        if not guild_config.get('logging', {}).get('log_joins', True):
            return
        
        account_age = (datetime.utcnow() - member.created_at).days
        
        embed = discord.Embed(
            title="📥 Member Joined",
            color=0x00ff00,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="User", value=format_user(member), inline=True)
        embed.add_field(name="Account Age", value=f"{account_age} days", inline=True)
        embed.add_field(name="Member Count", value=str(member.guild.member_count), inline=True)
        embed.add_field(name="Created At", value=f"<t:{int(member.created_at.timestamp())}:F>", inline=False)
        
        if member.avatar:
            embed.set_thumbnail(url=member.avatar.url)
        
        embed.set_footer(text=f"User ID: {member.id}")
        
        await self.send_log(member.guild, embed)
    
    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        """Log member leaves/kicks"""
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        if not guild_config.get('logging', {}).get('log_leaves', True):
            return
        
        # Check if it was a kick by looking at audit logs
        action_type = "Left"
        moderator = None
        reason = None
        
        try:
            async for entry in member.guild.audit_logs(action=discord.AuditLogAction.kick, limit=5):
                if entry.target == member and (datetime.utcnow() - entry.created_at).total_seconds() < 60:
                    action_type = "Kicked"
                    moderator = entry.user
                    reason = entry.reason
                    break
        except discord.Forbidden:
            pass
        
        embed = discord.Embed(
            title=f"📤 Member {action_type}",
            color=0xff6600,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="User", value=format_user(member), inline=True)
        embed.add_field(name="Member Count", value=str(member.guild.member_count), inline=True)
        
        if member.joined_at:
            days_in_server = (datetime.utcnow() - member.joined_at).days
            embed.add_field(name="Time in Server", value=f"{days_in_server} days", inline=True)
        
        if moderator:
            embed.add_field(name="Moderator", value=format_user(moderator), inline=True)
        
        if reason:
            embed.add_field(name="Reason", value=reason, inline=False)
        
        if member.avatar:
            embed.set_thumbnail(url=member.avatar.url)
        
        embed.set_footer(text=f"User ID: {member.id}")
        
        await self.send_log(member.guild, embed)
    
    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        """Log member bans"""
        guild_config = self.bot.config.get_guild_config(guild.id)
        if not guild_config.get('logging', {}).get('log_moderation', True):
            return
        
        moderator = None
        reason = None
        
        try:
            async for entry in guild.audit_logs(action=discord.AuditLogAction.ban, limit=5):
                if entry.target == user and (datetime.utcnow() - entry.created_at).total_seconds() < 60:
                    moderator = entry.user
                    reason = entry.reason
                    break
        except discord.Forbidden:
            pass
        
        embed = discord.Embed(
            title="🔨 Member Banned",
            color=0xff0000,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="User", value=format_user(user), inline=True)
        embed.add_field(name="User ID", value=str(user.id), inline=True)
        
        if moderator:
            embed.add_field(name="Moderator", value=format_user(moderator), inline=True)
        
        if reason:
            embed.add_field(name="Reason", value=reason, inline=False)
        
        if user.avatar:
            embed.set_thumbnail(url=user.avatar.url)
        
        embed.set_footer(text=f"User ID: {user.id}")
        
        await self.send_log(guild, embed)
    
    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User):
        """Log member unbans"""
        guild_config = self.bot.config.get_guild_config(guild.id)
        if not guild_config.get('logging', {}).get('log_moderation', True):
            return
        
        moderator = None
        reason = None
        
        try:
            async for entry in guild.audit_logs(action=discord.AuditLogAction.unban, limit=5):
                if entry.target == user and (datetime.utcnow() - entry.created_at).total_seconds() < 60:
                    moderator = entry.user
                    reason = entry.reason
                    break
        except discord.Forbidden:
            pass
        
        embed = discord.Embed(
            title="✅ Member Unbanned",
            color=0x00ff00,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="User", value=format_user(user), inline=True)
        embed.add_field(name="User ID", value=str(user.id), inline=True)
        
        if moderator:
            embed.add_field(name="Moderator", value=format_user(moderator), inline=True)
        
        if reason:
            embed.add_field(name="Reason", value=reason, inline=False)
        
        if user.avatar:
            embed.set_thumbnail(url=user.avatar.url)
        
        embed.set_footer(text=f"User ID: {user.id}")
        
        await self.send_log(guild, embed)
    
    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        """Log voice channel events"""
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        if not guild_config.get('logging', {}).get('log_voice', True):
            return
        
        # Only log significant voice events
        if before.channel == after.channel:
            return
        
        embed = discord.Embed(
            color=0x9932cc,
            timestamp=datetime.utcnow()
        )
        
        if before.channel is None and after.channel is not None:
            # User joined voice channel
            embed.title = "🔊 Voice Channel Joined"
            embed.add_field(name="User", value=format_user(member), inline=True)
            embed.add_field(name="Channel", value=after.channel.name, inline=True)
            
        elif before.channel is not None and after.channel is None:
            # User left voice channel
            embed.title = "🔇 Voice Channel Left"
            embed.add_field(name="User", value=format_user(member), inline=True)
            embed.add_field(name="Channel", value=before.channel.name, inline=True)
            
        elif before.channel != after.channel:
            # User moved between voice channels
            embed.title = "🔄 Voice Channel Moved"
            embed.add_field(name="User", value=format_user(member), inline=True)
            embed.add_field(name="From", value=before.channel.name, inline=True)
            embed.add_field(name="To", value=after.channel.name, inline=True)
        
        embed.set_footer(text=f"User ID: {member.id}")
        
        await self.send_log(member.guild, embed)
    
    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        """Log channel creation"""
        embed = discord.Embed(
            title="📝 Channel Created",
            color=0x00ff00,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="Channel", value=f"#{channel.name}", inline=True)
        embed.add_field(name="Type", value=str(channel.type).title(), inline=True)
        embed.add_field(name="ID", value=str(channel.id), inline=True)
        
        await self.send_log(channel.guild, embed)
    
    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        """Log channel deletion"""
        embed = discord.Embed(
            title="🗑️ Channel Deleted",
            color=0xff0000,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="Channel", value=f"#{channel.name}", inline=True)
        embed.add_field(name="Type", value=str(channel.type).title(), inline=True)
        embed.add_field(name="ID", value=str(channel.id), inline=True)
        
        await self.send_log(channel.guild, embed)
    
    @commands.Cog.listener()
    async def on_guild_role_create(self, role):
        """Log role creation"""
        embed = discord.Embed(
            title="👑 Role Created",
            color=0x00ff00,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="Role", value=role.name, inline=True)
        embed.add_field(name="Color", value=str(role.color), inline=True)
        embed.add_field(name="ID", value=str(role.id), inline=True)
        
        await self.send_log(role.guild, embed)
    
    @commands.Cog.listener()
    async def on_guild_role_delete(self, role):
        """Log role deletion"""
        embed = discord.Embed(
            title="🗑️ Role Deleted",
            color=0xff0000,
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="Role", value=role.name, inline=True)
        embed.add_field(name="Color", value=str(role.color), inline=True)
        embed.add_field(name="ID", value=str(role.id), inline=True)
        
        await self.send_log(role.guild, embed)
    
    @app_commands.command(name="log_config", description="Configure logging settings")
    @app_commands.describe(
        log_channel="Channel for log messages",
        log_deletions="Log message deletions",
        log_edits="Log message edits",
        log_joins="Log member joins",
        log_leaves="Log member leaves",
        log_moderation="Log moderation actions",
        log_voice="Log voice channel events"
    )
    async def log_config(self, interaction: discord.Interaction,
                        log_channel: discord.TextChannel = None,
                        log_deletions: bool = None,
                        log_edits: bool = None,
                        log_joins: bool = None,
                        log_leaves: bool = None,
                        log_moderation: bool = None,
                        log_voice: bool = None):
        """Configure logging settings"""
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                embed=create_error_embed("You need administrator permissions to use this command."),
                ephemeral=True
            )
        
        # Update configuration
        updates = {}
        
        if log_channel:
            updates['logging.log_channel'] = log_channel.id
        if log_deletions is not None:
            updates['logging.log_deletions'] = log_deletions
        if log_edits is not None:
            updates['logging.log_edits'] = log_edits
        if log_joins is not None:
            updates['logging.log_joins'] = log_joins
        if log_leaves is not None:
            updates['logging.log_leaves'] = log_leaves
        if log_moderation is not None:
            updates['logging.log_moderation'] = log_moderation
        if log_voice is not None:
            updates['logging.log_voice'] = log_voice
        
        for key, value in updates.items():
            self.bot.config.update_guild_config(interaction.guild.id, key, value)
        
        # Get current config
        guild_config = self.bot.config.get_guild_config(interaction.guild.id)
        logging_config = guild_config.get('logging', {})
        
        embed = create_success_embed(
            "📋 Logging Configuration Updated",
            "Logging settings have been updated."
        )
        
        current_log_channel = None
        if logging_config.get('log_channel'):
            current_log_channel = interaction.guild.get_channel(logging_config['log_channel'])
        
        embed.add_field(
            name="Current Settings",
            value=f"**Log Channel:** {current_log_channel.mention if current_log_channel else 'Not set'}\n"
                  f"**Log Deletions:** {logging_config.get('log_deletions', True)}\n"
                  f"**Log Edits:** {logging_config.get('log_edits', True)}\n"
                  f"**Log Joins:** {logging_config.get('log_joins', True)}\n"
                  f"**Log Leaves:** {logging_config.get('log_leaves', True)}\n"
                  f"**Log Moderation:** {logging_config.get('log_moderation', True)}\n"
                  f"**Log Voice:** {logging_config.get('log_voice', True)}",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed)

async def setup(bot):
    await bot.add_cog(Logging(bot))
