import discord
from discord.ext import commands
from discord import app_commands
import asyncio
import random
from datetime import datetime, timedelta
from typing import Optional
from utils import create_embed, create_error_embed, create_success_embed, safe_send

class VerificationView(discord.ui.View):
    """View for verification buttons"""
    
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog
    
    @discord.ui.button(label="Verify", style=discord.ButtonStyle.green, emoji="✅", custom_id="verify_button")
    async def verify_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Handle verification button click"""
        await self.cog.handle_verification(interaction)

class CaptchaView(discord.ui.View):
    """View for captcha verification"""
    
    def __init__(self, cog, answer: str):
        super().__init__(timeout=300)  # 5 minutes
        self.cog = cog
        self.answer = answer.lower()
    
    @discord.ui.button(label="Submit Answer", style=discord.ButtonStyle.primary, emoji="📝")
    async def submit_answer(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Handle captcha answer submission"""
        await interaction.response.send_modal(CaptchaModal(self.cog, self.answer))

class CaptchaModal(discord.ui.Modal):
    """Modal for captcha answer input"""
    
    def __init__(self, cog, answer: str):
        super().__init__(title="Verification Captcha")
        self.cog = cog
        self.answer = answer
        
        self.answer_input = discord.ui.TextInput(
            label="Enter the answer to the math problem:",
            placeholder="Type your answer here...",
            required=True,
            max_length=10
        )
        self.add_item(self.answer_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        """Handle captcha submission"""
        user_answer = self.answer_input.value.strip().lower()
        
        if user_answer == self.answer:
            await self.cog.verify_user(interaction.user, interaction.guild, "captcha")
            await interaction.response.send_message(
                embed=create_success_embed("✅ Verification successful! Welcome to the server."),
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                embed=create_error_embed("❌ Incorrect answer. Please try again."),
                ephemeral=True
            )

class Verification(commands.Cog):
    """User verification system"""
    
    def __init__(self, bot):
        self.bot = bot
        self.pending_verifications = {}
        
    @commands.Cog.listener()
    async def on_ready(self):
        """Add persistent verification view"""
        self.bot.add_view(VerificationView(self))
        
        # Start cleanup task
        self.bot.loop.create_task(self.cleanup_expired_verifications())
    
    async def cleanup_expired_verifications(self):
        """Clean up expired verification attempts"""
        while not self.bot.is_closed():
            try:
                now = datetime.utcnow()
                expired = []
                
                for key, data in self.pending_verifications.items():
                    if now >= data['expires']:
                        expired.append(key)
                
                for key in expired:
                    del self.pending_verifications[key]
                
                await asyncio.sleep(300)  # Check every 5 minutes
            except Exception as e:
                print(f"Error in cleanup_expired_verifications: {e}")
                await asyncio.sleep(300)
    
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Handle new member join for verification"""
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        verification_config = guild_config.get('verification', {})
        
        if not verification_config.get('enabled', False):
            return
        
        # Log join
        await self.bot.db.log_security_event(
            member.guild.id, 'member_join', member.id,
            details=f"Account age: {(datetime.utcnow() - member.created_at).days} days"
        )
        
        # Assign unverified role if configured
        unverified_role_id = verification_config.get('unverified_role')
        if unverified_role_id:
            try:
                unverified_role = member.guild.get_role(unverified_role_id)
                if unverified_role:
                    await member.add_roles(unverified_role, reason="New member - pending verification")
            except discord.Forbidden:
                pass
        
        # Send welcome message with verification instructions
        welcome_channel_id = verification_config.get('welcome_channel')
        if welcome_channel_id:
            welcome_channel = member.guild.get_channel(welcome_channel_id)
            if welcome_channel:
                await self.send_verification_message(welcome_channel, member)
        
        # Set verification timeout
        timeout = verification_config.get('timeout', 600)
        self.pending_verifications[f"{member.guild.id}_{member.id}"] = {
            'expires': datetime.utcnow() + timedelta(seconds=timeout),
            'member': member
        }
        
        # Schedule timeout action
        asyncio.create_task(self.handle_verification_timeout(member, timeout))
    
    async def send_verification_message(self, channel: discord.TextChannel, member: discord.Member):
        """Send verification message to channel"""
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        verification_config = guild_config.get('verification', {})
        method = verification_config.get('method', 'reaction')
        
        embed = create_embed(
            f"👋 Welcome to {member.guild.name}!",
            f"{member.mention}, please verify yourself to access the server.",
            color=0x00aaff
        )
        
        if method == 'reaction':
            embed.add_field(
                name="How to verify:",
                value="React with ✅ to this message to verify your account.",
                inline=False
            )
            
            message = await safe_send(channel, embed=embed)
            if message:
                await message.add_reaction("✅")
                
        elif method == 'button':
            embed.add_field(
                name="How to verify:",
                value="Click the button below to verify your account.",
                inline=False
            )
            
            view = VerificationView(self)
            await safe_send(channel, embed=embed, view=view)
            
        elif method == 'captcha':
            # Generate simple math captcha
            num1 = random.randint(1, 20)
            num2 = random.randint(1, 20)
            answer = str(num1 + num2)
            
            embed.add_field(
                name="Captcha Verification:",
                value=f"Solve this math problem: **{num1} + {num2} = ?**",
                inline=False
            )
            embed.add_field(
                name="How to verify:",
                value="Click the button below and enter your answer.",
                inline=False
            )
            
            view = CaptchaView(self, answer)
            await safe_send(channel, embed=embed, view=view)
    
    async def handle_verification_timeout(self, member: discord.Member, timeout: int):
        """Handle verification timeout"""
        await asyncio.sleep(timeout)
        
        # Check if still pending verification
        key = f"{member.guild.id}_{member.id}"
        if key not in self.pending_verifications:
            return
        
        # Check if user is still in server and not verified
        try:
            member = await member.guild.fetch_member(member.id)
            if await self.bot.db.is_user_verified(member.guild.id, member.id):
                return
        except discord.NotFound:
            # Member left the server
            if key in self.pending_verifications:
                del self.pending_verifications[key]
            return
        
        guild_config = self.bot.config.get_guild_config(member.guild.id)
        verification_config = guild_config.get('verification', {})
        
        # Take timeout action (kick unverified user)
        try:
            await member.kick(reason="Failed to verify within time limit")
            
            await self.bot.db.log_security_event(
                member.guild.id, 'verification_timeout', member.id,
                details="User kicked for failing to verify",
                severity='medium'
            )
            
            # Update stats
            await self.bot.db.increment_stat(member.guild.id, 'verification_timeouts')
            
        except discord.Forbidden:
            pass
        
        # Clean up
        if key in self.pending_verifications:
            del self.pending_verifications[key]
    
    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        """Handle verification reactions"""
        if payload.user_id == self.bot.user.id:
            return
        
        if str(payload.emoji) != "✅":
            return
        
        guild = self.bot.get_guild(payload.guild_id)
        if not guild:
            return
        
        member = guild.get_member(payload.user_id)
        if not member:
            return
        
        guild_config = self.bot.config.get_guild_config(guild.id)
        verification_config = guild_config.get('verification', {})
        
        if not verification_config.get('enabled', False):
            return
        
        if verification_config.get('method') != 'reaction':
            return
        
        # Check if user is already verified
        if await self.bot.db.is_user_verified(guild.id, member.id):
            return
        
        await self.verify_user(member, guild, 'reaction')
    
    async def handle_verification(self, interaction: discord.Interaction):
        """Handle button verification"""
        guild_config = self.bot.config.get_guild_config(interaction.guild.id)
        verification_config = guild_config.get('verification', {})
        
        if not verification_config.get('enabled', False):
            return await interaction.response.send_message(
                embed=create_error_embed("Verification is not enabled on this server."),
                ephemeral=True
            )
        
        if verification_config.get('method') != 'button':
            return await interaction.response.send_message(
                embed=create_error_embed("Button verification is not the configured method."),
                ephemeral=True
            )
        
        # Check if already verified
        if await self.bot.db.is_user_verified(interaction.guild.id, interaction.user.id):
            return await interaction.response.send_message(
                embed=create_error_embed("You are already verified!"),
                ephemeral=True
            )
        
        await self.verify_user(interaction.user, interaction.guild, 'button')
        await interaction.response.send_message(
            embed=create_success_embed("✅ Verification successful! Welcome to the server."),
            ephemeral=True
        )
    
    async def verify_user(self, member: discord.Member, guild: discord.Guild, method: str):
        """Verify a user"""
        # Mark as verified in database
        await self.bot.db.set_user_verified(guild.id, member.id, method)
        
        # Remove from pending verifications
        key = f"{guild.id}_{member.id}"
        if key in self.pending_verifications:
            del self.pending_verifications[key]
        
        guild_config = self.bot.config.get_guild_config(guild.id)
        verification_config = guild_config.get('verification', {})
        
        # Add verified role
        verified_role_id = verification_config.get('verified_role')
        if verified_role_id:
            try:
                verified_role = guild.get_role(verified_role_id)
                if verified_role and verified_role not in member.roles:
                    await member.add_roles(verified_role, reason=f"Verified via {method}")
            except discord.Forbidden:
                pass
        
        # Remove unverified role
        unverified_role_id = verification_config.get('unverified_role')
        if unverified_role_id:
            try:
                unverified_role = guild.get_role(unverified_role_id)
                if unverified_role and unverified_role in member.roles:
                    await member.remove_roles(unverified_role, reason=f"Verified via {method}")
            except discord.Forbidden:
                pass
        
        # Log verification
        await self.bot.db.log_security_event(
            guild.id, 'user_verified', member.id,
            details=f"Verification method: {method}"
        )
        
        # Update stats
        await self.bot.db.increment_stat(guild.id, 'verifications_completed')
    
    @app_commands.command(name="verify_setup", description="Set up user verification system")
    @app_commands.describe(
        enabled="Enable or disable verification",
        method="Verification method (reaction, button, or captcha)",
        timeout="Verification timeout in minutes",
        verified_role="Role to assign to verified users",
        unverified_role="Role to assign to unverified users",
        welcome_channel="Channel for verification messages"
    )
    async def verify_setup(self, interaction: discord.Interaction, enabled: bool,
                          method: str = None, timeout: int = None,
                          verified_role: discord.Role = None,
                          unverified_role: discord.Role = None,
                          welcome_channel: discord.TextChannel = None):
        """Set up verification system"""
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(
                embed=create_error_embed("You need administrator permissions to use this command."),
                ephemeral=True
            )
        
        valid_methods = ['reaction', 'button', 'captcha']
        if method and method not in valid_methods:
            return await interaction.response.send_message(
                embed=create_error_embed(f"Invalid method. Valid methods: {', '.join(valid_methods)}"),
                ephemeral=True
            )
        
        # Update configuration
        updates = {'verification.enabled': enabled}
        
        if method:
            updates['verification.method'] = method
        if timeout:
            updates['verification.timeout'] = timeout * 60  # Convert to seconds
        if verified_role:
            updates['verification.verified_role'] = verified_role.id
        if unverified_role:
            updates['verification.unverified_role'] = unverified_role.id
        if welcome_channel:
            updates['verification.welcome_channel'] = welcome_channel.id
        
        for key, value in updates.items():
            self.bot.config.update_guild_config(interaction.guild.id, key, value)
        
        # Create response embed
        embed = create_success_embed(
            "🔐 Verification System Updated",
            f"Verification has been {'enabled' if enabled else 'disabled'}."
        )
        
        if enabled:
            guild_config = self.bot.config.get_guild_config(interaction.guild.id)
            verification_config = guild_config.get('verification', {})
            
            embed.add_field(
                name="Current Settings",
                value=f"Method: {verification_config.get('method', 'reaction')}\n"
                      f"Timeout: {verification_config.get('timeout', 600) // 60} minutes\n"
                      f"Verified Role: {verified_role.mention if verified_role else 'None'}\n"
                      f"Unverified Role: {unverified_role.mention if unverified_role else 'None'}\n"
                      f"Welcome Channel: {welcome_channel.mention if welcome_channel else 'None'}",
                inline=False
            )
        
        await interaction.response.send_message(embed=embed)
    
    @app_commands.command(name="force_verify", description="Manually verify a user")
    @app_commands.describe(user="The user to verify")
    async def force_verify(self, interaction: discord.Interaction, user: discord.Member):
        """Manually verify a user"""
        if not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message(
                embed=create_error_embed("You need manage roles permission to use this command."),
                ephemeral=True
            )
        
        if await self.bot.db.is_user_verified(interaction.guild.id, user.id):
            return await interaction.response.send_message(
                embed=create_error_embed("User is already verified."),
                ephemeral=True
            )
        
        await self.verify_user(user, interaction.guild, 'manual')
        
        await interaction.response.send_message(
            embed=create_success_embed(
                f"✅ {user.mention} has been manually verified.",
                f"Verified by: {interaction.user.mention}"
            )
        )

async def setup(bot):
    await bot.add_cog(Verification(bot))
