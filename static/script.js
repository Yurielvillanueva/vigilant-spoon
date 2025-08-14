// Security Bot Dashboard JavaScript

class Dashboard {
    constructor() {
        this.currentGuild = null;
        this.charts = {};
        this.updateInterval = null;
        this.init();
    }

    async init() {
        this.setupEventListeners();
        await this.loadBotStatus();
        await this.loadGuilds();
        this.startAutoUpdate();
    }

    setupEventListeners() {
        // Navigation
        document.querySelectorAll('.nav-link[data-section]').forEach(link => {
            link.addEventListener('click', (e) => {
                e.preventDefault();
                this.showSection(link.dataset.section);
                this.updateNavigation(link);
            });
        });

        // Form submissions
        document.getElementById('moderation-settings')?.addEventListener('submit', (e) => {
            e.preventDefault();
            this.saveModerationSettings();
        });

        document.getElementById('antiraid-settings')?.addEventListener('submit', (e) => {
            e.preventDefault();
            this.saveAntiRaidSettings();
        });
    }

    updateNavigation(activeLink) {
        document.querySelectorAll('.nav-link').forEach(link => {
            link.classList.remove('active');
        });
        activeLink.classList.add('active');
    }

    showSection(sectionId) {
        document.querySelectorAll('.content-section').forEach(section => {
            section.style.display = 'none';
        });
        
        const targetSection = document.getElementById(`${sectionId}-section`);
        if (targetSection) {
            targetSection.style.display = 'block';
            
            // Load section-specific data
            switch (sectionId) {
                case 'overview':
                    this.loadOverview();
                    break;
                case 'servers':
                    this.loadServers();
                    break;
                case 'analytics':
                    this.loadAnalytics();
                    break;
                case 'events':
                    this.loadSecurityEvents();
                    break;
                case 'infractions':
                    this.loadInfractions();
                    break;
                case 'settings':
                    this.loadSettings();
                    break;
            }
        }
    }

    async loadBotStatus() {
        try {
            const response = await fetch('/api/bot/status');
            const data = await response.json();
            
            const botInfo = data.bot;
            document.getElementById('bot-name').textContent = botInfo.name;
            document.getElementById('bot-status').textContent = `${botInfo.guild_count} servers • ${botInfo.user_count} users`;
            document.getElementById('bot-uptime').textContent = botInfo.uptime;
            
            if (botInfo.avatar) {
                document.getElementById('bot-avatar').src = botInfo.avatar;
            }
            
            // Update stats cards
            document.getElementById('total-servers').textContent = botInfo.guild_count;
            document.getElementById('total-users').textContent = botInfo.user_count.toLocaleString();
            
        } catch (error) {
            console.error('Failed to load bot status:', error);
        }
    }

    async loadGuilds() {
        try {
            const response = await fetch('/api/guilds');
            const guilds = await response.json();
            
            this.renderGuildsList(guilds);
            
            // Select first guild by default
            if (guilds.length > 0) {
                this.currentGuild = guilds[0];
            }
            
        } catch (error) {
            console.error('Failed to load guilds:', error);
        }
    }

    renderGuildsList(guilds) {
        const container = document.getElementById('servers-list');
        container.innerHTML = '';
        
        guilds.forEach(guild => {
            const card = this.createGuildCard(guild);
            container.appendChild(card);
        });
    }

    createGuildCard(guild) {
        const col = document.createElement('div');
        col.className = 'col-md-6 col-lg-4 mb-4';
        
        col.innerHTML = `
            <div class="card server-card h-100" data-guild-id="${guild.id}">
                <div class="card-body">
                    <div class="d-flex align-items-center mb-3">
                        <img src="${guild.icon || '/static/default-server.png'}" 
                             alt="${guild.name}" class="server-avatar me-3">
                        <div>
                            <h5 class="card-title mb-1">${guild.name}</h5>
                            <small class="text-muted">${guild.member_count} members</small>
                        </div>
                    </div>
                    <div class="d-flex justify-content-between">
                        <button class="btn btn-primary btn-sm" onclick="dashboard.selectGuild(${guild.id})">
                            <i class="fas fa-cog"></i> Manage
                        </button>
                        <button class="btn btn-info btn-sm" onclick="dashboard.viewGuildStats(${guild.id})">
                            <i class="fas fa-chart-line"></i> Stats
                        </button>
                    </div>
                </div>
            </div>
        `;
        
        return col;
    }

    async selectGuild(guildId) {
        try {
            const response = await fetch(`/api/guilds/${guildId}/stats`);
            const data = await response.json();
            this.currentGuild = data.guild;
            
            this.showSection('settings');
            await this.loadGuildSettings(guildId);
            
        } catch (error) {
            console.error('Failed to select guild:', error);
        }
    }

    async viewGuildStats(guildId) {
        try {
            const response = await fetch(`/api/guilds/${guildId}/stats`);
            const data = await response.json();
            this.currentGuild = data.guild;
            
            this.showSection('analytics');
            this.renderGuildAnalytics(data);
            
        } catch (error) {
            console.error('Failed to load guild stats:', error);
        }
    }

    renderGuildAnalytics(data) {
        // Create detailed analytics chart
        const ctx = document.getElementById('detailedChart').getContext('2d');
        
        if (this.charts.detailed) {
            this.charts.detailed.destroy();
        }
        
        this.charts.detailed = new Chart(ctx, {
            type: 'line',
            data: {
                labels: this.generateDateLabels(7),
                datasets: [
                    {
                        label: 'Security Events',
                        data: this.generateRandomData(7, 0, 20),
                        borderColor: 'rgb(255, 99, 132)',
                        tension: 0.1
                    },
                    {
                        label: 'Moderation Actions',
                        data: this.generateRandomData(7, 0, 15),
                        borderColor: 'rgb(54, 162, 235)',
                        tension: 0.1
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true
                    }
                }
            }
        });
    }

    async loadOverview() {
        this.loadSecurityChart();
        this.loadEventTypeChart();
    }

    loadSecurityChart() {
        const ctx = document.getElementById('securityChart').getContext('2d');
        
        if (this.charts.security) {
            this.charts.security.destroy();
        }
        
        this.charts.security = new Chart(ctx, {
            type: 'line',
            data: {
                labels: this.generateDateLabels(7),
                datasets: [
                    {
                        label: 'Security Events',
                        data: this.generateRandomData(7, 0, 30),
                        borderColor: 'rgb(255, 99, 132)',
                        backgroundColor: 'rgba(255, 99, 132, 0.2)',
                        tension: 0.1
                    },
                    {
                        label: 'Warnings Issued',
                        data: this.generateRandomData(7, 0, 20),
                        borderColor: 'rgb(255, 205, 86)',
                        backgroundColor: 'rgba(255, 205, 86, 0.2)',
                        tension: 0.1
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true
                    }
                }
            }
        });
    }

    loadEventTypeChart() {
        const ctx = document.getElementById('eventTypeChart').getContext('2d');
        
        if (this.charts.eventType) {
            this.charts.eventType.destroy();
        }
        
        this.charts.eventType = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: ['Spam', 'Content Filter', 'Raids', 'User Verification', 'Other'],
                datasets: [{
                    data: [30, 25, 15, 20, 10],
                    backgroundColor: [
                        'rgb(255, 99, 132)',
                        'rgb(54, 162, 235)',
                        'rgb(255, 205, 86)',
                        'rgb(75, 192, 192)',
                        'rgb(153, 102, 255)'
                    ]
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false
            }
        });
    }

    async loadSecurityEvents() {
        if (!this.currentGuild) {
            document.getElementById('events-table').querySelector('tbody').innerHTML = 
                '<tr><td colspan="6" class="text-center">Please select a server first</td></tr>';
            return;
        }
        
        try {
            const response = await fetch(`/api/guilds/${this.currentGuild.id}/security_events`);
            const events = await response.json();
            
            this.renderEventsTable(events);
            
        } catch (error) {
            console.error('Failed to load security events:', error);
        }
    }

    renderEventsTable(events) {
        const tbody = document.getElementById('events-table').querySelector('tbody');
        tbody.innerHTML = '';
        
        if (events.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="text-center">No security events found</td></tr>';
            return;
        }
        
        events.forEach(event => {
            const row = document.createElement('tr');
            row.innerHTML = `
                <td>${new Date(event.created_at).toLocaleString()}</td>
                <td>${event.event_type.replace('_', ' ').toUpperCase()}</td>
                <td><span class="badge severity-${event.severity}">${event.severity}</span></td>
                <td class="text-truncate-2">${event.details || 'N/A'}</td>
                <td>${event.user_id || 'N/A'}</td>
                <td>${event.channel_id || 'N/A'}</td>
            `;
            tbody.appendChild(row);
        });
    }

    async loadInfractions() {
        if (!this.currentGuild) {
            document.getElementById('infractions-table').querySelector('tbody').innerHTML = 
                '<tr><td colspan="6" class="text-center">Please select a server first</td></tr>';
            return;
        }
        
        try {
            const response = await fetch(`/api/guilds/${this.currentGuild.id}/infractions`);
            const infractions = await response.json();
            
            this.renderInfractionsTable(infractions);
            
        } catch (error) {
            console.error('Failed to load infractions:', error);
        }
    }

    renderInfractionsTable(infractions) {
        const tbody = document.getElementById('infractions-table').querySelector('tbody');
        tbody.innerHTML = '';
        
        if (infractions.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="text-center">No infractions found</td></tr>';
            return;
        }
        
        infractions.forEach(infraction => {
            const row = document.createElement('tr');
            row.innerHTML = `
                <td>${new Date(infraction.created_at).toLocaleDateString()}</td>
                <td>${infraction.user_id}</td>
                <td><span class="badge bg-warning">${infraction.type}</span></td>
                <td class="text-truncate-2">${infraction.reason}</td>
                <td>${infraction.moderator_id}</td>
                <td><span class="badge ${infraction.active ? 'bg-danger' : 'bg-success'}">${infraction.active ? 'Active' : 'Resolved'}</span></td>
            `;
            tbody.appendChild(row);
        });
    }

    async loadGuildSettings(guildId) {
        try {
            const response = await fetch(`/api/guilds/${guildId}/config`);
            const config = await response.json();
            
            this.populateSettingsForm(config);
            
        } catch (error) {
            console.error('Failed to load guild settings:', error);
        }
    }

    populateSettingsForm(config) {
        // Moderation settings
        const moderation = config.moderation || {};
        document.getElementById('auto-moderate').checked = moderation.auto_moderate || false;
        document.getElementById('timeout-duration').value = moderation.timeout_duration || 600;
        document.getElementById('max-warnings').value = moderation.max_warnings || 3;
        
        // Anti-raid settings
        const antiraid = config.antiraid || {};
        document.getElementById('antiraid-enabled').checked = antiraid.enabled || false;
        document.getElementById('join-threshold').value = antiraid.join_threshold || 10;
        document.getElementById('time-window').value = antiraid.time_window || 60;
    }

    async saveModerationSettings() {
        if (!this.currentGuild) {
            this.showAlert('Please select a server first', 'warning');
            return;
        }
        
        const settings = {
            'moderation.auto_moderate': document.getElementById('auto-moderate').checked,
            'moderation.timeout_duration': parseInt(document.getElementById('timeout-duration').value),
            'moderation.max_warnings': parseInt(document.getElementById('max-warnings').value)
        };
        
        try {
            const response = await fetch(`/api/guilds/${this.currentGuild.id}/config`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(settings)
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.showAlert('Moderation settings saved successfully', 'success');
            } else {
                this.showAlert(result.error || 'Failed to save settings', 'danger');
            }
            
        } catch (error) {
            console.error('Failed to save moderation settings:', error);
            this.showAlert('Failed to save settings', 'danger');
        }
    }

    async saveAntiRaidSettings() {
        if (!this.currentGuild) {
            this.showAlert('Please select a server first', 'warning');
            return;
        }
        
        const settings = {
            'antiraid.enabled': document.getElementById('antiraid-enabled').checked,
            'antiraid.join_threshold': parseInt(document.getElementById('join-threshold').value),
            'antiraid.time_window': parseInt(document.getElementById('time-window').value)
        };
        
        try {
            const response = await fetch(`/api/guilds/${this.currentGuild.id}/config`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(settings)
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.showAlert('Anti-raid settings saved successfully', 'success');
            } else {
                this.showAlert(result.error || 'Failed to save settings', 'danger');
            }
            
        } catch (error) {
            console.error('Failed to save anti-raid settings:', error);
            this.showAlert('Failed to save settings', 'danger');
        }
    }

    showAlert(message, type) {
        const alertHtml = `
            <div class="alert alert-${type} alert-dismissible fade show" role="alert">
                ${message}
                <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
            </div>
        `;
        
        const container = document.querySelector('main');
        container.insertAdjacentHTML('afterbegin', alertHtml);
        
        setTimeout(() => {
            const alert = container.querySelector('.alert');
            if (alert) {
                alert.remove();
            }
        }, 5000);
    }

    generateDateLabels(days) {
        const labels = [];
        for (let i = days - 1; i >= 0; i--) {
            const date = new Date();
            date.setDate(date.getDate() - i);
            labels.push(date.toLocaleDateString());
        }
        return labels;
    }

    generateRandomData(count, min, max) {
        const data = [];
        for (let i = 0; i < count; i++) {
            data.push(Math.floor(Math.random() * (max - min + 1)) + min);
        }
        return data;
    }

    startAutoUpdate() {
        this.updateInterval = setInterval(async () => {
            await this.loadBotStatus();
            
            // Update current section data
            const activeSection = document.querySelector('.nav-link.active')?.dataset.section;
            if (activeSection === 'overview') {
                this.loadOverview();
            }
        }, 30000); // Update every 30 seconds
    }

    stopAutoUpdate() {
        if (this.updateInterval) {
            clearInterval(this.updateInterval);
            this.updateInterval = null;
        }
    }
}

// Initialize dashboard when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.dashboard = new Dashboard();
});

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
    if (window.dashboard) {
        window.dashboard.stopAutoUpdate();
    }
});
