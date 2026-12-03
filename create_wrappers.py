#!/usr/bin/env python
"""
Create wrapper modules in src/atof/ to maintain backward compatibility
while redirecting to the new locations.
"""

from pathlib import Path

WRAPPERS = {
    'src/atof/__init__.py': '''"""ATOF Intelligent Token Optimizer - Reorganized structure"""
# Backward compatibility imports from reorganized modules

# Core
from atof.core.service import optimize
from atof.core.models import OptimizeRequest, OptimizeResponse, OptimizationReport, FeatureDecision

__all__ = [
    'optimize',
    'OptimizeRequest',
    'OptimizeResponse',
    'OptimizationReport',
    'FeatureDecision',
]
''',

    'src/atof/cli.py': '''"""CLI module - redirects to new location"""
from atof.api.cli import main

__all__ = ['main']
''',

    'src/atof/mcp_server.py': '''"""MCP Server module - redirects to new location"""
from atof.mcp.mcp_server import main, app, MCP_TOOLS

__all__ = ['main', 'app', 'MCP_TOOLS']
''',

    'src/atof/mcp_setup.py': '''"""MCP Setup module - redirects to new location"""
from atof.mcp.mcp_setup import main

__all__ = ['main']
''',

    'src/atof/benchmark_cli.py': '''"""Benchmark CLI module - redirects to new location"""
from atof.telemetry.benchmark_cli import main

__all__ = ['main']
''',

    'src/atof/universal_cli.py': '''"""Universal CLI module - redirects to new location"""
from atof.integrations.universal_cli import main

__all__ = ['main']
''',

    'src/atof/universal_onboard.py': '''"""Universal Onboard module - redirects to new location"""
from atof.integrations.universal_onboard import main

__all__ = ['main']
''',
}

def create_wrapper_modules():
    """Create compatibility wrapper modules."""
    base_dir = Path('.')
    created_count = 0
    
    print("Creating backward compatibility wrapper modules...")
    print("=" * 80)
    
    for file_path, content in WRAPPERS.items():
        target = base_dir / file_path
        # Only create if it doesn't already exist
        if not target.exists():
            target.write_text(content)
            print(f"Created: {target}")
            created_count += 1
        else:
            print(f"Skipped (exists): {target}")
    
    print("=" * 80)
    print(f"Created {created_count} wrapper modules")

if __name__ == '__main__':
    create_wrapper_modules()
