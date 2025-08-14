import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
import asyncio
import json
from aiohttp import web
import aiohttp_cors
from typing import Dict, List, Optional
from utils import create_embed, create_error_embed, create_success_embed, chunk_text
import logging

class Dashboard(commands.Cog):
    """Web dashboard for security bot management and analytics"""
    
    def __init__(self, bot):
        self.bot = bot
        self.app = None
        self.runner = None
        self.site = None
        self.routes = web.RouteTableDef()
        self.setup_routes()
        
    async def cog_load(self):
        """Start the web server when cog loads"""
        await self.start_web_server()
    
    async def cog_unload(self):
        """Stop the web server when cog unloads"""
        await self.stop_web_server()
    
    def setup_routes(self):
        """Setup web routes"""
        
        @self.routes.get('/')
        async def dashboard_home(request):
            """Main dashboard page"""
            with open('templates/dashboard.html', 'r') as f:
                html_content = f.read()
            return web.Response(text=html_content, content_type='text/html')
        
        @self.routes.get('/static/{filename}')
        async def static_files(request):
            """Serve static files"""
            filename = request.match_info['filename']
            try:
                if filename.endswith('.css'):
                    with open(f'static/{filename}', 'r') as f:
                        content = f.read()
                    return web.Response(text=content, content_type='text/css')
                elif filename.endswith('.js'):
                    with open(f'static/{filename}', 'r') as f:
                        content = f.read()
                    return web.Response(text=content, content_type='application/javascript')
            except FileNotFoundError:
                return web.Response(status=404, text='File not found')
        
        @self.routes.get('/api/guilds')
        async def api_guilds(request):
            """Get list of guilds the bot is in"""
            guilds = []
            for guild in self.bot.guilds:
                guilds.append({
                    'id': guild.id,
                    'name': guild.name,
                    'icon': str(guild.icon.url) if guild.icon else None,
                    'member_count': guild.member_count,
                    'owner_id': guild.owner_id
                })
            return web.json_response(guilds)
        
        @self.routes.get('/api/guilds/{guild_id}/stats')
        async def api_guild_stats(request):
            """Get guild statistics"""
            guild_id = int(request.match_info['guild_id'])
            
            # Get basic guild info
            guild = self.bot.get_guild(guild_id)
            if not guild:
                return web.json_response({'error': 'Guild not found'}, status=404)
            
            # Get security stats from database
            stats = await self.bot.db.get_stats(guild_id, days=30)
            
            # Get recent security events
            async with self.bot.db.lock:
                async with self.bot.db.db_path as db:
                    async with db.execute(
                        '''SELECT event_type, COUNT(*) as count, severity 
                           FROM security_events 
                           WHERE guild_id = ? AND created_at > datetime('now', '-7 days')
                           GROUP BY event_type, severity
                           ORDER BY count DESC''',
                        (guild_id,)
                    ) as cursor:
                        events = await cursor.fetchall()
            
            # Get user infraction counts
            async with self.bot.db.lock:
                async with self.bot.db.db_path as db:
                    async with db.execute(
                        '''SELECT type, COUNT(*) as count 
                           FROM user_infractions 
                           WHERE guild_id = ? AND created_at > datetime('now', '-30 days')
                           GROUP BY type
                           ORDER BY count DESC''',
                        (guild_id,)
                    ) as cursor:
                        infractions = await cursor.fetchall()
            
            return web.json_response({
                'guild': {
                    'id': guild.id,
                    'name': guild.name,
                    'member_count': guild.member_count,
                    'icon': str(guild.icon.url) if guild.icon else None
                },
                'stats': stats,
                'recent_events': [{'type': row[0], 'count': row[1], 'severity': row[2]} for row in events],
                'infractions': [{'type': row[0], 'count': row[1]} for row in infractions]
            })
        
        @self.routes.get('/api/guilds/{guild_id}/config')
        async def api_guild_config(request):
            """Get guild configuration"""
            guild_id = int(request.match_info['guild_id'])
            config = self.bot.config.get_guild_config(guild_id)
            return web.json_response(config)
        
        @self.routes.post('/api/guilds/{guild_id}/config')
        async def api_update_guild_config(request):
            """Update guild configuration"""
            guild_id = int(request.match_info['guild_id'])
            
            try:
                data = await request.json()
                
                # Validate and update configuration
                for key, value in data.items():
                    self.bot.config.update_guild_config(guild_id, key, value)
                
                return web.json_response({'success': True, 'message': 'Configuration updated'})
            
            except Exception as e:
                return web.json_response({'error': str(e)}, status=400)
        
        @self.routes.get('/api/guilds/{guild_id}/infractions')
        async def api_guild_infractions(request):
            """Get recent infractions for a guild"""
            guild_id = int(request.match_info['guild_id'])
            limit = int(request.query.get('limit', 50))
            
            async with self.bot.db.lock:
                async with self.bot.db.db_path as db:
                    async with db.execute(
                        '''SELECT ui.*, u.name as user_name, m.name as mod_name
                           FROM user_infractions ui
                           LEFT JOIN users u ON ui.user_id = u.id
                           LEFT JOIN users m ON ui.moderator_id = m.id
                           WHERE ui.guild_id = ?
                           ORDER BY ui.created_at DESC
                           LIMIT ?''',
                        (guild_id, limit)
                    ) as cursor:
                        infractions = await cursor.fetchall()
            
            return web.json_response([dict(row) for row in infractions])
        
        @self.routes.get('/api/guilds/{guild_id}/security_events')
        async def api_security_events(request):
            """Get recent security events for a guild"""
            guild_id = int(request.match_info['guild_id'])
            limit = int(request.query.get('limit', 100))
            
            async with self.bot.db.lock:
                async with self.bot.db.db_path as db:
                    async with db.execute(
                        '''SELECT * FROM security_events 
                           WHERE guild_id = ?
                           ORDER BY created_at DESC
                           LIMIT ?''',
                        (guild_id, limit)
                    ) as cursor:
                        events = await cursor.fetchall()
            
            return web.json_response([dict(row) for row in events])
        
        @self.routes.post('/api/guilds/{guild_id}/actions/lockdown')
        async def api_lockdown(request):
            """Initiate or lift lockdown"""
            guild_id = int(request.match_info['guild_id'])
            data = await request.json()
            
            guild = self.bot.get_guild(guild_id)
            if not guild:
                return web.json_response({'error': 'Guild not found'}, status=404)
            
            # Get anti-raid cog
            antiraid_cog = self.bot.get_cog('AntiRaid')
            if not antiraid_cog:
                return web.json_response({'error': 'Anti-raid system not available'}, status=500)
            
            action = data.get('action')  # 'initiate' or 'lift'
            
            if action == 'initiate':
                duration = data.get('duration', 300)  # Default 5 minutes
                reason = data.get('reason', 'Manual lockdown via dashboard')
                
                await antiraid_cog.initiate_lockdown(guild, duration, reason)
                return web.json_response({'success': True, 'message': 'Lockdown initiated'})
            
            elif action == 'lift':
                await antiraid_cog.lift_lockdown(guild_id)
                return web.json_response({'success': True, 'message': 'Lockdown lifted'})
            
            else:
                return web.json_response({'error': 'Invalid action'}, status=400)
        
        @self.routes.get('/api/bot/status')
        async def api_bot_status(request):
            """Get bot status information"""
            return web.json_response({
                'bot': {
                    'name': self.bot.user.name,
                    'id': self.bot.user.id,
                    'avatar': str(self.bot.user.avatar.url) if self.bot.user.avatar else None,
                    'guild_count': len(self.bot.guilds),
                    'user_count': sum(guild.member_count for guild in self.bot.guilds),
                    'uptime': str(datetime.utcnow() - self.bot.start_time) if hasattr(self.bot, 'start_time') else 'Unknown'
                },
                'system': {
                    'latency': round(self.bot.latency * 1000, 2),
                    'version': discord.__version__
                }
            })
    
    async def start_web_server(self):
        """Start the web server"""
        try:
            self.app = web.Application()
            
            # Add CORS support
            cors = aiohttp_cors.setup(self.app, defaults={
                "*": aiohttp_cors.ResourceOptions(
                    allow_credentials=True,
                    expose_headers="*",
                    allow_headers="*",
                    allow_methods="*"
                )
            })
            
            # Add routes
            self.app.router.add_routes(self.routes)
            
            # Add CORS to all routes
            for route in list(self.app.router.routes()):
                cors.add(route)
            
            # Start server
            self.runner = web.AppRunner(self.app)
            await self.runner.setup()
            
            self.site = web.TCPSite(self.runner, '0.0.0.0', 5000)
            await self.site.start()
            
            logging.info("Dashboard web server started on http://0.0.0.0:5000")
            
        except Exception as e:
            logging.error(f"Failed to start web server: {e}")
    
    async def stop_web_server(self):
        """Stop the web server"""
        if self.site:
            await self.site.stop()
        if self.runner:
            await self.runner.cleanup()
        logging.info("Dashboard web server stopped")
    
    @app_commands.command(name="dashboard", description="Get dashboard information")
    async def dashboard_command(self, interaction: discord.Interaction):
        """Dashboard command"""
        embed = create_embed(
            "🖥️ Security Bot Dashboard",
            "Access the web dashboard for detailed analytics and configuration.",
            color=0x00aaff
        )
        
        embed.add_field(
            name="Dashboard URL",
            value="http://localhost:5000",
            inline=False
        )
        
        embed.add_field(
            name="Features",
            value="• Server statistics and analytics\n"
                  "• Configuration management\n"
                  "• Security event monitoring\n"
                  "• User infraction tracking\n"
                  "• Real-time bot status",
            inline=False
        )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @app_commands.command(name="server_stats", description="Get server security statistics")
    async def server_stats(self, interaction: discord.Interaction, days: int = 7):
        """Get server statistics"""
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message(
                embed=create_error_embed("You need manage server permissions to view statistics."),
                ephemeral=True
            )
        
        if days < 1 or days > 90:
            return await interaction.response.send_message(
                embed=create_error_embed("Days must be between 1 and 90."),
                ephemeral=True
            )
        
        # Get statistics from database
        stats = await self.bot.db.get_stats(interaction.guild.id, days)
        
        embed = create_embed(
            f"📊 Server Statistics ({days} days)",
            f"Security statistics for {interaction.guild.name}",
            color=0x00aaff
        )
        
        # Security actions
        security_stats = []
        for metric, data in stats.items():
            if data:
                total = sum(entry['value'] for entry in data)
                security_stats.append(f"**{metric.replace('_', ' ').title()}:** {total}")
        
        if security_stats:
            embed.add_field(
                name="Security Actions",
                value="\n".join(security_stats[:10]),  # Limit to 10 entries
                inline=False
            )
        else:
            embed.add_field(
                name="Security Actions",
                value="No security actions recorded in this period.",
                inline=False
            )
        
        # Guild info
        embed.add_field(
            name="Server Info",
            value=f"**Members:** {interaction.guild.member_count}\n"
                  f"**Channels:** {len(interaction.guild.channels)}\n"
                  f"**Roles:** {len(interaction.guild.roles)}",
            inline=True
        )
        
        # Bot info
        embed.add_field(
            name="Bot Status",
            value=f"**Latency:** {round(self.bot.latency * 1000)}ms\n"
                  f"**Servers:** {len(self.bot.guilds)}\n"
                  f"**Commands:** {len(self.bot.tree.get_commands())}",
            inline=True
        )
        
        await interaction.response.send_message(embed=embed)
    
    @app_commands.command(name="security_report", description="Generate a security report")
    async def security_report(self, interaction: discord.Interaction, days: int = 7):
        """Generate a comprehensive security report"""
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message(
                embed=create_error_embed("You need manage server permissions to generate reports."),
                ephemeral=True
            )
        
        await interaction.response.defer(ephemeral=True)
        
        # Get comprehensive data
        guild_id = interaction.guild.id
        
        # Recent security events
        async with self.bot.db.lock:
            async with self.bot.db.db_path as db:
                # Security events
                async with db.execute(
                    '''SELECT event_type, severity, COUNT(*) as count
                       FROM security_events 
                       WHERE guild_id = ? AND created_at > datetime('now', '-{} days')
                       GROUP BY event_type, severity
                       ORDER BY count DESC'''.format(days),
                    (guild_id,)
                ) as cursor:
                    events = await cursor.fetchall()
                
                # User infractions
                async with db.execute(
                    '''SELECT type, COUNT(*) as count
                       FROM user_infractions 
                       WHERE guild_id = ? AND created_at > datetime('now', '-{} days')
                       GROUP BY type
                       ORDER BY count DESC'''.format(days),
                    (guild_id,)
                ) as cursor:
                    infractions = await cursor.fetchall()
                
                # Top offenders
                async with db.execute(
                    '''SELECT user_id, COUNT(*) as infraction_count
                       FROM user_infractions 
                       WHERE guild_id = ? AND created_at > datetime('now', '-{} days')
                       GROUP BY user_id
                       ORDER BY infraction_count DESC
                       LIMIT 10'''.format(days),
                    (guild_id,)
                ) as cursor:
                    top_offenders = await cursor.fetchall()
        
        # Create detailed report
        report_lines = [
            f"# Security Report for {interaction.guild.name}",
            f"**Period:** Last {days} days",
            f"**Generated:** {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}",
            "",
            "## Security Events",
        ]
        
        if events:
            for event_type, severity, count in events:
                report_lines.append(f"- **{event_type.replace('_', ' ').title()}** ({severity}): {count}")
        else:
            report_lines.append("- No security events recorded")
        
        report_lines.extend([
            "",
            "## Moderation Actions",
        ])
        
        if infractions:
            for infraction_type, count in infractions:
                report_lines.append(f"- **{infraction_type.title()}**: {count}")
        else:
            report_lines.append("- No moderation actions recorded")
        
        if top_offenders:
            report_lines.extend([
                "",
                "## Top Offenders",
            ])
            
            for user_id, count in top_offenders:
                try:
                    user = interaction.guild.get_member(user_id) or await self.bot.fetch_user(user_id)
                    report_lines.append(f"- {user.name}#{user.discriminator}: {count} infractions")
                except:
                    report_lines.append(f"- User ID {user_id}: {count} infractions")
        
        # Configuration status
        guild_config = self.bot.config.get_guild_config(guild_id)
        report_lines.extend([
            "",
            "## Current Configuration",
            f"- **Auto-moderation:** {'Enabled' if guild_config.get('moderation', {}).get('auto_moderate', True) else 'Disabled'}",
            f"- **Anti-raid protection:** {'Enabled' if guild_config.get('antiraid', {}).get('enabled', True) else 'Disabled'}",
            f"- **User verification:** {'Enabled' if guild_config.get('verification', {}).get('enabled', False) else 'Disabled'}",
            f"- **Logging:** {'Enabled' if guild_config.get('logging', {}).get('enabled', True) else 'Disabled'}",
        ])
        
        report_text = "\n".join(report_lines)
        
        # Split into chunks if too long
        chunks = chunk_text(report_text, 1900)
        
        for i, chunk in enumerate(chunks):
            embed = create_embed(
                f"🛡️ Security Report {'(Part {}/{})'.format(i+1, len(chunks)) if len(chunks) > 1 else ''}",
                f"```markdown\n{chunk}\n```",
                color=0x00aaff
            )
            
            if i == 0:
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send(embed=embed, ephemeral=True)

async def setup(bot):
    # Set bot start time for uptime calculation
    if not hasattr(bot, 'start_time'):
        bot.start_time = datetime.utcnow()
    
    await bot.add_cog(Dashboard(bot))
