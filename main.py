import asyncio
import logging
import os
import discord
from discord.ext import commands
from database import DatabaseManager
from config import Config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('security_bot.log'),
        logging.StreamHandler()
    ]
)

class SecurityBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(
            command_prefix=commands.when_mentioned_or('!'),
            intents=intents,
            help_command=None,
            case_insensitive=True
        )
        
        self.config = Config()
        self.db = DatabaseManager()
        
    async def setup_hook(self):
        """Initialize bot components"""
        # Initialize database
        await self.db.initialize()
        
        # Load cogs
        cogs = [
            'cogs.moderation',
            'cogs.verification',
            'cogs.antiraid',
            'cogs.logging',
            'cogs.dashboard'
        ]
        
        for cog in cogs:
            try:
                await self.load_extension(cog)
                logging.info(f'Loaded cog: {cog}')
            except Exception as e:
                logging.error(f'Failed to load cog {cog}: {e}')
        
        # Sync slash commands
        try:
            synced = await self.tree.sync()
            logging.info(f'Synced {len(synced)} slash commands')
        except Exception as e:
            logging.error(f'Failed to sync commands: {e}')
    
    async def on_ready(self):
        """Bot ready event"""
        logging.info(f'{self.user} has connected to Discord!')
        logging.info(f'Bot is in {len(self.guilds)} servers')
        
        # Set status
        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="for security threats"
            )
        )
    
    async def on_guild_join(self, guild):
        """Set up new guild"""
        logging.info(f'Joined new guild: {guild.name} (ID: {guild.id})')
        await self.db.create_guild_config(guild.id)
        
        # Send welcome message to system channel
        if guild.system_channel:
            embed = discord.Embed(
                title="🛡️ Security Bot Activated",
                description="Thank you for adding me to your server! I'm here to help keep your community safe.",
                color=0x00ff00
            )
            embed.add_field(
                name="Getting Started",
                value="Use `/config` to set up your security preferences and `/help` to see all available commands.",
                inline=False
            )
            embed.add_field(
                name="Features",
                value="• Auto-moderation\n• Anti-raid protection\n• User verification\n• Comprehensive logging\n• Content filtering",
                inline=False
            )
            
            try:
                await guild.system_channel.send(embed=embed)
            except discord.Forbidden:
                pass
    
    async def on_guild_remove(self, guild):
        """Clean up when removed from guild"""
        logging.info(f'Removed from guild: {guild.name} (ID: {guild.id})')
        await self.db.cleanup_guild_data(guild.id)
    
    async def on_error(self, event, *args, **kwargs):
        """Global error handler"""
        logging.error(f'Error in event {event}', exc_info=True)

async def main():
    """Main entry point"""
    bot = SecurityBot()
    
    # Get token from environment
    token = os.getenv('DISCORD_TOKEN')
    if not token:
        logging.error('DISCORD_TOKEN environment variable not found!')
        return
    
    try:
        await bot.start(token)
    except KeyboardInterrupt:
        logging.info('Bot shutdown requested')
    except Exception as e:
        logging.error(f'Bot crashed: {e}', exc_info=True)
    finally:
        await bot.close()

if __name__ == '__main__':
    asyncio.run(main())
