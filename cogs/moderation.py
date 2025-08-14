import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
from typing import Optional
import asyncio
from utils import (
    parse_time, format_time, create_embed, create_error_embed, 
    create_success_embed, send_dm, sanitize_reason, safe_send
)

class Moderation(commands.Cog):
    """Moderation commands and auto-moderation system"""
    
    def __init__(self, bot):
        self.bot = bot
        self.active_timeouts = {}
        
    @commands.Cog.listener()
    async def on_ready(self):
        """Start background tasks when cog is ready"""
        self.bot.loop.create_task(self.cleanup_expired_timeouts())
    
    async def cleanup_expired_timeouts(self):
        """Clean up expired timeouts"""
        while not self.bot.is_closed():
            try:
                now = datetime.utcnow()
                expired = []
                
                for key, expires_at in self.active_timeouts.items():
                    if now >= expires_at:
                        expired.append(key)
                
                for key in expired:
                    del self.active_timeouts[key]
                
                await asyncio.sleep(60)  # Check every minute
            except Exception as e:
                print(f"Error in cleanup_expired_timeouts: {e}")
                await asyncio.sleep(60)
    
    async def has_mod_permissions(self, member: discord.Member) -> bool:
        """Check if member has moderation permissions"""
        if member.guild_permissions.administrator:
            return True
        
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        mod_roles = guild_config.get('permissions', {}).get('mod_roles', [])
        admin_roles = guild_config.get('permissions', {}).get('admin_roles', [])
        
        member_roles = [role.id for role in member.roles]
        return any(role_id in member_roles for role_id in mod_roles + admin_roles)
    
    async def is_immune(self, member: discord.Member) -> bool:
        """Check if member is immune to moderation"""
        if member.guild_permissions.administrator:
            return True
        
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        immune_roles = guild_config.get('permissions', {}).get('immune_roles', [])
        immune_users = guild_config.get('permissions', {}).get('immune_users', [])
        
        if member.id in immune_users:
            return True
        
        member_roles = [role.id for role in member.roles]
        return any(role_id in member_roles for role_id in immune_roles)
    
    @app_commands.command(name="warn", description="Warn a user")
    @app_commands.describe(
        user="The user to warn",
        reason="Reason for the warning"
    )
    async def warn(self, interaction: discord.Interaction, user: discord.Member, reason: str = "No reason provided"):
        """Warn a user"""
        if not await self.has_mod_permissions(interaction.user):
            return await interaction.response.send_message(
                embed=create_error_embed("You don't have permission to use this command."),
                ephemeral=True
            )
        
        if await self.is_immune(user):
            return await interaction.response.send_message(
                embed=create_error_embed("This user is immune to moderation actions."),
                ephemeral=True
            )
        
        reason = sanitize_reason(reason)
        
        # Add infraction to database
        await self.bot.db.add_infraction(
            interaction.guild.id, user.id, interaction.user.id, 'warn', reason
        )
        
        # Get total warnings
        infractions = await self.bot.db.get_user_infractions(interaction.guild.id, user.id)
        warnings = [i for i in infractions if i['type'] == 'warn']
        warning_count = len(warnings)
        
        # Log security event
        await self.bot.db.log_security_event(
            interaction.guild.id, 'warn', user.id,
            details=f"Warning #{warning_count}: {reason}",
            severity='low'
        )
        
        # Create embed
        embed = create_embed(
            "⚠️ User Warned",
            f"{user.mention} has been warned.",
            color=0xffaa00,
            fields=[
                {"name": "Reason", "value": reason, "inline": False},
                {"name": "Warning Count", "value": str(warning_count), "inline": True},
                {"name": "Moderator", "value": interaction.user.mention, "inline": True}
            ]
        )
        
        await interaction.response.send_message(embed=embed)
        
        # Send DM to user
        dm_embed = create_embed(
            f"⚠️ Warning from {interaction.guild.name}",
            f"You have been warned by a moderator.",
            color=0xffaa00,
            fields=[
                {"name": "Reason", "value": reason, "inline": False},
                {"name": "Warning Count", "value": str(warning_count), "inline": True}
            ]
        )
        await send_dm(user, dm_embed)
        
        # Check for auto-escalation
        guild_config = self.bot.config.get_guild_config(interaction.guild.id)
        if guild_config.get('moderation', {}).get('escalation_enabled', True):
            max_warnings = guild_config.get('moderation', {}).get('max_warnings', 3)
            
            if warning_count >= max_warnings:
                timeout_duration = guild_config.get('moderation', {}).get('timeout_duration', 600)
                await self.timeout_user(user, interaction.user, f"Exceeded maximum warnings ({max_warnings})", timeout_duration)
        
        # Update stats
        await self.bot.db.increment_stat(interaction.guild.id, 'warnings_issued')
    
    @app_commands.command(name="timeout", description="Timeout a user")
    @app_commands.describe(
        user="The user to timeout",
        duration="Duration (e.g., 10m, 1h, 2d)",
        reason="Reason for the timeout"
    )
    async def timeout(self, interaction: discord.Interaction, user: discord.Member, 
                     duration: str, reason: str = "No reason provided"):
        """Timeout a user"""
        if not await self.has_mod_permissions(interaction.user):
            return await interaction.response.send_message(
                embed=create_error_embed("You don't have permission to use this command."),
                ephemeral=True
            )
        
        if await self.is_immune(user):
            return await interaction.response.send_message(
                embed=create_error_embed("This user is immune to moderation actions."),
                ephemeral=True
            )
        
        # Parse duration
        time_delta = parse_time(duration)
        if not time_delta:
            return await interaction.response.send_message(
                embed=create_error_embed("Invalid duration format. Use formats like: 10m, 1h, 2d"),
                ephemeral=True
            )
        
        if time_delta.total_seconds() > 2419200:  # 28 days max
            return await interaction.response.send_message(
                embed=create_error_embed("Timeout duration cannot exceed 28 days."),
                ephemeral=True
            )
        
        reason = sanitize_reason(reason)
        await self.timeout_user(user, interaction.user, reason, int(time_delta.total_seconds()))
        
        await interaction.response.send_message(
            embed=create_success_embed(
                f"🔇 {user.mention} has been timed out for {format_time(int(time_delta.total_seconds()))}.",
                f"Reason: {reason}"
            )
        )
    
    async def timeout_user(self, user: discord.Member, moderator: discord.Member, 
                          reason: str, duration: int):
        """Internal method to timeout a user"""
        try:
            until = discord.utils.utcnow() + timedelta(seconds=duration)
            await user.timeout(until, reason=f"{moderator}: {reason}")
            
            # Add to database
            await self.bot.db.add_infraction(
                user.guild.id, user.id, moderator.id, 'timeout', reason, until
            )
            
            # Log event
            await self.bot.db.log_security_event(
                user.guild.id, 'timeout', user.id,
                details=f"Duration: {format_time(duration)}, Reason: {reason}",
                severity='medium'
            )
            
            # Send DM
            dm_embed = create_embed(
                f"🔇 Timeout from {user.guild.name}",
                f"You have been timed out for {format_time(duration)}.",
                color=0xff6600,
                fields=[{"name": "Reason", "value": reason, "inline": False}]
            )
            await send_dm(user, dm_embed)
            
            # Update stats
            await self.bot.db.increment_stat(user.guild.id, 'timeouts_issued')
            
        except discord.Forbidden:
            pass
    
    @app_commands.command(name="kick", description="Kick a user from the server")
    @app_commands.describe(
        user="The user to kick",
        reason="Reason for the kick"
    )
    async def kick(self, interaction: discord.Interaction, user: discord.Member, 
                  reason: str = "No reason provided"):
        """Kick a user"""
        if not await self.has_mod_permissions(interaction.user):
            return await interaction.response.send_message(
                embed=create_error_embed("You don't have permission to use this command."),
                ephemeral=True
            )
        
        if await self.is_immune(user):
            return await interaction.response.send_message(
                embed=create_error_embed("This user is immune to moderation actions."),
                ephemeral=True
            )
        
        if user.top_role >= interaction.user.top_role:
            return await interaction.response.send_message(
                embed=create_error_embed("You cannot kick someone with a higher or equal role."),
                ephemeral=True
            )
        
        reason = sanitize_reason(reason)
        
        # Send DM before kicking
        dm_embed = create_embed(
            f"👢 Kicked from {interaction.guild.name}",
            "You have been kicked from the server.",
            color=0xff9900,
            fields=[{"name": "Reason", "value": reason, "inline": False}]
        )
        await send_dm(user, dm_embed)
        
        try:
            await user.kick(reason=f"{interaction.user}: {reason}")
            
            # Add to database
            await self.bot.db.add_infraction(
                interaction.guild.id, user.id, interaction.user.id, 'kick', reason
            )
            
            # Log event
            await self.bot.db.log_security_event(
                interaction.guild.id, 'kick', user.id,
                details=f"Reason: {reason}",
                severity='high'
            )
            
            await interaction.response.send_message(
                embed=create_success_embed(
                    f"👢 {user.mention} has been kicked.",
                    f"Reason: {reason}"
                )
            )
            
            # Update stats
            await self.bot.db.increment_stat(interaction.guild.id, 'kicks_issued')
            
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=create_error_embed("I don't have permission to kick this user."),
                ephemeral=True
            )
    
    @app_commands.command(name="ban", description="Ban a user from the server")
    @app_commands.describe(
        user="The user to ban",
        reason="Reason for the ban",
        delete_messages="Delete messages from the last X days (0-7)"
    )
    async def ban(self, interaction: discord.Interaction, user: discord.Member, 
                 reason: str = "No reason provided", delete_messages: int = 0):
        """Ban a user"""
        if not await self.has_mod_permissions(interaction.user):
            return await interaction.response.send_message(
                embed=create_error_embed("You don't have permission to use this command."),
                ephemeral=True
            )
        
        if await self.is_immune(user):
            return await interaction.response.send_message(
                embed=create_error_embed("This user is immune to moderation actions."),
                ephemeral=True
            )
        
        if user.top_role >= interaction.user.top_role:
            return await interaction.response.send_message(
                embed=create_error_embed("You cannot ban someone with a higher or equal role."),
                ephemeral=True
            )
        
        if delete_messages < 0 or delete_messages > 7:
            delete_messages = 0
        
        reason = sanitize_reason(reason)
        
        # Send DM before banning
        dm_embed = create_embed(
            f"🔨 Banned from {interaction.guild.name}",
            "You have been banned from the server.",
            color=0xff0000,
            fields=[{"name": "Reason", "value": reason, "inline": False}]
        )
        await send_dm(user, dm_embed)
        
        try:
            await user.ban(reason=f"{interaction.user}: {reason}", delete_message_days=delete_messages)
            
            # Add to database
            await self.bot.db.add_infraction(
                interaction.guild.id, user.id, interaction.user.id, 'ban', reason
            )
            
            # Log event
            await self.bot.db.log_security_event(
                interaction.guild.id, 'ban', user.id,
                details=f"Reason: {reason}",
                severity='critical'
            )
            
            await interaction.response.send_message(
                embed=create_success_embed(
                    f"🔨 {user.mention} has been banned.",
                    f"Reason: {reason}"
                )
            )
            
            # Update stats
            await self.bot.db.increment_stat(interaction.guild.id, 'bans_issued')
            
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=create_error_embed("I don't have permission to ban this user."),
                ephemeral=True
            )
    
    @app_commands.command(name="unban", description="Unban a user")
    @app_commands.describe(
        user_id="The ID of the user to unban",
        reason="Reason for the unban"
    )
    async def unban(self, interaction: discord.Interaction, user_id: str, 
                   reason: str = "No reason provided"):
        """Unban a user"""
        if not await self.has_mod_permissions(interaction.user):
            return await interaction.response.send_message(
                embed=create_error_embed("You don't have permission to use this command."),
                ephemeral=True
            )
        
        try:
            user_id = int(user_id)
        except ValueError:
            return await interaction.response.send_message(
                embed=create_error_embed("Invalid user ID format."),
                ephemeral=True
            )
        
        reason = sanitize_reason(reason)
        
        try:
            user = await self.bot.fetch_user(user_id)
            await interaction.guild.unban(user, reason=f"{interaction.user}: {reason}")
            
            # Log event
            await self.bot.db.log_security_event(
                interaction.guild.id, 'unban', user_id,
                details=f"Reason: {reason}",
                severity='low'
            )
            
            await interaction.response.send_message(
                embed=create_success_embed(
                    f"✅ {user.name}#{user.discriminator} has been unbanned.",
                    f"Reason: {reason}"
                )
            )
            
            # Update stats
            await self.bot.db.increment_stat(interaction.guild.id, 'unbans_issued')
            
        except discord.NotFound:
            await interaction.response.send_message(
                embed=create_error_embed("User not found or not banned."),
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=create_error_embed("I don't have permission to unban users."),
                ephemeral=True
            )
    
    @app_commands.command(name="infractions", description="View user infractions")
    @app_commands.describe(user="The user to check infractions for")
    async def infractions(self, interaction: discord.Interaction, user: discord.Member):
        """View user infractions"""
        if not await self.has_mod_permissions(interaction.user):
            return await interaction.response.send_message(
                embed=create_error_embed("You don't have permission to use this command."),
                ephemeral=True
            )
        
        infractions = await self.bot.db.get_user_infractions(interaction.guild.id, user.id, active_only=False)
        
        if not infractions:
            return await interaction.response.send_message(
                embed=create_embed(
                    "📋 User Infractions",
                    f"{user.mention} has no infractions on record.",
                    color=0x00ff00
                )
            )
        
        # Group by type
        infraction_counts = {}
        for infraction in infractions:
            infraction_type = infraction['type']
            if infraction_type not in infraction_counts:
                infraction_counts[infraction_type] = 0
            infraction_counts[infraction_type] += 1
        
        # Create embed
        embed = create_embed(
            "📋 User Infractions",
            f"Infractions for {user.mention}",
            color=0xff6600,
            fields=[
                {"name": "Total Infractions", "value": str(len(infractions)), "inline": True},
                {"name": "Breakdown", "value": "\n".join([f"{k.title()}: {v}" for k, v in infraction_counts.items()]), "inline": True}
            ]
        )
        
        # Add recent infractions
        recent = infractions[:5]  # Last 5 infractions
        recent_text = []
        
        for infraction in recent:
            date = datetime.fromisoformat(infraction['created_at']).strftime('%Y-%m-%d')
            recent_text.append(f"**{infraction['type'].title()}** - {date}\n{infraction['reason'][:100]}...")
        
        if recent_text:
            embed.add_field(
                name="Recent Infractions",
                value="\n\n".join(recent_text),
                inline=False
            )
        
        await interaction.response.send_message(embed=embed)
    
    @app_commands.command(name="clear", description="Clear messages from a channel")
    @app_commands.describe(
        amount="Number of messages to clear (1-100)",
        reason="Reason for clearing messages"
    )
    async def clear(self, interaction: discord.Interaction, amount: int, 
                   reason: str = "Channel cleanup"):
        """Clear messages from channel"""
        if not await self.has_mod_permissions(interaction.user):
            return await interaction.response.send_message(
                embed=create_error_embed("You don't have permission to use this command."),
                ephemeral=True
            )
        
        if amount < 1 or amount > 100:
            return await interaction.response.send_message(
                embed=create_error_embed("Amount must be between 1 and 100."),
                ephemeral=True
            )
        
        reason = sanitize_reason(reason)
        
        try:
            deleted = await interaction.channel.purge(limit=amount, reason=f"{interaction.user}: {reason}")
            
            # Log event
            await self.bot.db.log_security_event(
                interaction.guild.id, 'bulk_delete', channel_id=interaction.channel.id,
                details=f"Deleted {len(deleted)} messages. Reason: {reason}",
                severity='medium'
            )
            
            # Send confirmation (delete after 5 seconds)
            embed = create_success_embed(
                f"🗑️ Cleared {len(deleted)} messages.",
                f"Reason: {reason}"
            )
            
            await interaction.response.send_message(embed=embed, delete_after=5)
            
            # Update stats
            await self.bot.db.increment_stat(interaction.guild.id, 'messages_deleted', len(deleted))
            
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=create_error_embed("I don't have permission to delete messages."),
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Moderation(bot))
