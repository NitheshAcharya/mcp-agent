"""Zero-config local prototype MCP catalog seeding for SQLite prototype storage."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.models.entities import MCPServer

_DEFAULT_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "name": "github",
        "title": "GitHub",
        "description": "Manage repositories, pull requests, issues, code search, and branches on GitHub.",
        "package_name": "@modelcontextprotocol/server-github",
        "runtime": "node",
        "transport": "stdio",
        "source_url": "https://github.com/modelcontextprotocol/servers",
        "repository_url": "https://github.com/modelcontextprotocol/servers",
        "documentation_url": "https://modelcontextprotocol.io",
        "version": "1.0.0",
        "category": "Development",
        "capabilities": ["source_code_management", "repository_management", "issue_tracking"],
        "verified_status": "verified",
        "registry_identifier": "io.github/github-mcp",
        "registry_source": "catalog",
        "install_metadata": {
            "recommended_method": "npm",
            "packages": [{"registry_type": "npm", "identifier": "@modelcontextprotocol/server-github"}],
            "required_env_vars": [{"name": "GITHUB_PERSONAL_ACCESS_TOKEN", "required": True}],
        },
    },
    {
        "name": "postgres",
        "title": "PostgreSQL",
        "description": "Inspect database schemas, tables, and execute read-only SQL queries against PostgreSQL.",
        "package_name": "@modelcontextprotocol/server-postgres",
        "runtime": "node",
        "transport": "stdio",
        "source_url": "https://github.com/modelcontextprotocol/servers",
        "repository_url": "https://github.com/modelcontextprotocol/servers",
        "documentation_url": "https://modelcontextprotocol.io",
        "version": "1.0.0",
        "category": "Database",
        "capabilities": ["database", "database_access", "sql_querying"],
        "verified_status": "verified",
        "registry_identifier": "io.modelcontextprotocol/postgres",
        "registry_source": "catalog",
        "install_metadata": {
            "recommended_method": "npm",
            "packages": [{"registry_type": "npm", "identifier": "@modelcontextprotocol/server-postgres"}],
            "required_env_vars": [{"name": "POSTGRES_CONNECTION_STRING", "required": True}],
        },
    },
    {
        "name": "filesystem",
        "title": "Filesystem",
        "description": "Read, write, search, and organize files inside user-approved local directories.",
        "package_name": "@modelcontextprotocol/server-filesystem",
        "runtime": "node",
        "transport": "stdio",
        "source_url": "https://github.com/modelcontextprotocol/servers",
        "repository_url": "https://github.com/modelcontextprotocol/servers",
        "documentation_url": "https://modelcontextprotocol.io",
        "version": "1.0.0",
        "category": "Productivity",
        "capabilities": ["filesystem_access", "file_management"],
        "verified_status": "verified",
        "registry_identifier": "io.modelcontextprotocol/filesystem",
        "registry_source": "catalog",
        "install_metadata": {
            "recommended_method": "npm",
            "packages": [{"registry_type": "npm", "identifier": "@modelcontextprotocol/server-filesystem"}],
            "required_env_vars": [],
        },
    },
    {
        "name": "figma",
        "title": "Figma",
        "description": "Inspect Figma design files, components, styles, and design tokens.",
        "package_name": "figma-developer-mcp",
        "runtime": "node",
        "transport": "stdio",
        "source_url": "https://github.com/GLips/Figma-Context-MCP",
        "repository_url": "https://github.com/GLips/Figma-Context-MCP",
        "documentation_url": "https://modelcontextprotocol.io",
        "version": "1.0.0",
        "category": "Design",
        "capabilities": ["design_integration", "ui_tokens"],
        "verified_status": "verified",
        "registry_identifier": "com.figma/figma-mcp",
        "registry_source": "catalog",
        "install_metadata": {
            "recommended_method": "npm",
            "packages": [{"registry_type": "npm", "identifier": "figma-developer-mcp"}],
            "required_env_vars": [{"name": "FIGMA_ACCESS_TOKEN", "required": True}],
        },
    },
    {
        "name": "notion",
        "title": "Notion",
        "description": "Search, read, and update Notion pages and databases shared with your integration.",
        "package_name": "@notionhq/notion-mcp-server",
        "runtime": "node",
        "transport": "stdio",
        "source_url": "https://github.com/makenotion/notion-mcp-server",
        "repository_url": "https://github.com/makenotion/notion-mcp-server",
        "documentation_url": "https://developers.notion.com",
        "version": "1.0.0",
        "category": "Productivity",
        "capabilities": ["documentation", "productivity", "knowledge_base"],
        "verified_status": "verified",
        "registry_identifier": "com.notion/notion-mcp",
        "registry_source": "catalog",
        "install_metadata": {
            "recommended_method": "npm",
            "packages": [{"registry_type": "npm", "identifier": "@notionhq/notion-mcp-server"}],
            "required_env_vars": [{"name": "NOTION_API_KEY", "required": True}],
        },
    },
    {
        "name": "slack",
        "title": "Slack",
        "description": "Read Slack channels, search threads, and post approved updates.",
        "package_name": "@modelcontextprotocol/server-slack",
        "runtime": "node",
        "transport": "stdio",
        "source_url": "https://github.com/modelcontextprotocol/servers",
        "repository_url": "https://github.com/modelcontextprotocol/servers",
        "documentation_url": "https://modelcontextprotocol.io",
        "version": "1.0.0",
        "category": "Productivity",
        "capabilities": ["communication", "messaging"],
        "verified_status": "verified",
        "registry_identifier": "io.modelcontextprotocol/slack",
        "registry_source": "catalog",
        "install_metadata": {
            "recommended_method": "npm",
            "packages": [{"registry_type": "npm", "identifier": "@modelcontextprotocol/server-slack"}],
            "required_env_vars": [{"name": "SLACK_BOT_TOKEN", "required": True}],
        },
    },
)


def seed_catalog_if_empty(engine: Engine) -> None:
    """Populate baseline verified MCP servers when starting with an empty local store."""
    with Session(engine) as session:
        existing = session.scalar(select(MCPServer.id).limit(1))
        if existing is not None:
            return
        for item in _DEFAULT_CATALOG:
            session.add(MCPServer(id=uuid.uuid4(), **item))
        session.commit()
