import json
import os
from typing import Dict, Any, Optional
from datetime import timedelta

class Config:
    """Configuration management class"""
    
    def __init__(self):
        self.config_file = 'config.json'
        self.default_config = {
            'moderation': {
                'auto_moderate': True,
                'delete_spam': True,
                'timeout_duration': 600,  # 10 minutes
                'max_warnings': 3,
                'escalation_enabled': True
            },
            'spam_filter': {
                'enabled': True,
                'message_threshold': 5,
                'time_window': 10,
                'duplicate_threshold': 3,
                'caps_threshold': 0.7,
                'emoji_threshold': 10
            },
            'content_filter': {
                'enabled': True,
                'profanity_filter': True,
                'link_filter': True,
                'invite_filter': True,
                'attachment_filter': True,
                'allowed_domains': [],
                'blocked_words': []
            },
            'verification': {
                'enabled': False,
                'method': 'reaction',  # 'reaction', 'button', 'captcha'
                'timeout': 600,  # 10 minutes
                'verified_role': None,
                'unverified_role': None,
                'welcome_channel': None
            },
            'antiraid': {
                'enabled': True,
                'join_threshold': 10,
                'time_window': 60,
                'account_age_threshold': 7,  # days
                'lockdown_duration': 300,  # 5 minutes
                'auto_ban': False
            },
            'logging': {
                'enabled': True,
                'log_channel': None,
                'log_deletions': True,
                'log_edits': True,
                'log_joins': True,
                'log_leaves': True,
                'log_moderation': True,
                'log_voice': True
            },
            'permissions': {
                'admin_roles': [],
                'mod_roles': [],
                'immune_roles': [],
                'immune_users': []
            },
            'notifications': {
                'dm_on_action': True,
                'ping_mods': True,
                'security_alerts': True
            }
        }
        
        self.load_config()
    
    def load_config(self):
        """Load configuration from file"""
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r') as f:
                    self.config = json.load(f)
            else:
                self.config = self.default_config.copy()
                self.save_config()
        except Exception as e:
            print(f"Error loading config: {e}")
            self.config = self.default_config.copy()
    
    def save_config(self):
        """Save configuration to file"""
        try:
            with open(self.config_file, 'w') as f:
                json.dump(self.config, f, indent=4)
        except Exception as e:
            print(f"Error saving config: {e}")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value"""
        keys = key.split('.')
        value = self.config
        
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        
        return value
    
    def set(self, key: str, value: Any):
        """Set configuration value"""
        keys = key.split('.')
        config = self.config
        
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        
        config[keys[-1]] = value
        self.save_config()
    
    def get_guild_config(self, guild_id: int) -> Dict[str, Any]:
        """Get guild-specific configuration"""
        guild_key = f'guild_{guild_id}'
        return self.config.get(guild_key, self.default_config.copy())
    
    def set_guild_config(self, guild_id: int, config: Dict[str, Any]):
        """Set guild-specific configuration"""
        guild_key = f'guild_{guild_id}'
        self.config[guild_key] = config
        self.save_config()
    
    def update_guild_config(self, guild_id: int, key: str, value: Any):
        """Update specific guild configuration value"""
        guild_config = self.get_guild_config(guild_id)
        keys = key.split('.')
        config = guild_config
        
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        
        config[keys[-1]] = value
        self.set_guild_config(guild_id, guild_config)
