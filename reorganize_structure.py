#!/usr/bin/env python
"""
Reorganize ATOF project structure to follow the proper hierarchy.

Maps files from flat src/atof/ structure to organized subdirectories:
- core/: Core functionality (service, orchestrator, planner, analyzer)
- optimizers/: Engine and optimization logic
- mcp/: MCP server and integration
- integrations/: IDE and agent integrations
- authentication/: Security and auth
- telemetry/: Analytics and metrics
- api/: REST API endpoints
"""

import os
import shutil
from pathlib import Path

# Define the reorganization mapping
REORGANIZATION_MAP = {
    # Core modules
    'src/atof/core': [
        'service.py',
        'orchestrator.py',
        'planner.py',
        'analyzer.py',
        'models.py',
        'registry.py',
        'detection.py',
    ],
    
    # Optimization engines and algorithms
    'src/atof/optimizers': [
        'engines',  # directory
        'native_runtime.py',
        'review_runtime.py',
        'application.py',
        'fidelity.py',
        'measurement.py',
        'delivery.py',
        'adapter_policy.py',
        'adapters.py',
        'structured.py',
        'hybrid.py',
        'universal_bridge.py',
    ],
    
    # MCP server and protocol
    'src/atof/mcp': [
        'mcp_server.py',
        'mcp_setup.py',
        'mcp_smoke.py',
    ],
    
    # IDE and agent integrations
    'src/atof/integrations': [
        'ide.py',
        'universal.py',
        'universal_cli.py',
        'universal_onboard.py',
        'browser.py',
        'codex_gateway.py',
        'agent_capabilities.py',
        'feature_state.py',
    ],
    
    # Authentication and security
    'src/atof/authentication': [
        'universal_security.py',
        'control.py',
    ],
    
    # Telemetry and analytics
    'src/atof/telemetry': [
        'analytics.py',
        'matched_usage.py',
        'copilot_usage.py',
        'benchmark.py',
        'benchmark_cli.py',
    ],
    
    # REST API
    'src/atof/api': [
        'api.py',
        'cli.py',
        'premodel.py',
        'readiness.py',
        'verify_platform.py',
        'verify_structured.py',
    ],
}

# Additional directories/modules to move
DIRECTORY_MOVES = {
    'src/atof/catalog': 'src/atof/core/catalog',
    'src/atof/legacy': 'src/atof/core/legacy',
    'src/atof/ui': 'src/atof/api/ui',
}

def reorganize():
    base_dir = Path('.')
    moved_count = 0
    
    print("Starting project reorganization...")
    print("=" * 80)
    
    # Move files to their new locations
    for target_dir, files in REORGANIZATION_MAP.items():
        target_path = base_dir / target_dir
        target_path.mkdir(parents=True, exist_ok=True)
        
        # Create __init__.py if it doesn't exist
        init_file = target_path / '__init__.py'
        if not init_file.exists():
            init_file.touch()
            print(f"Created: {init_file}")
        
        for file_or_dir in files:
            source = base_dir / 'src/atof' / file_or_dir
            dest = target_path / file_or_dir
            
            if source.exists():
                if source.is_dir():
                    if dest.exists():
                        shutil.rmtree(dest)
                    shutil.copytree(source, dest)
                    print(f"Moved: {source} -> {dest}")
                else:
                    shutil.copy2(source, dest)
                    print(f"Moved: {source} -> {dest}")
                moved_count += 1
            else:
                print(f"Warning: Source not found - {source}")
    
    # Move directories
    print("\nMoving complex directories...")
    for source_dir, dest_dir in DIRECTORY_MOVES.items():
        source = base_dir / source_dir
        dest = base_dir / dest_dir
        
        if source.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(source, dest)
            print(f"Moved: {source} -> {dest}")
            moved_count += 1
        else:
            print(f"Warning: Directory not found - {source}")
    
    print("\n" + "=" * 80)
    print(f"Reorganization complete! Moved {moved_count} files/directories")
    print("\nNote: Old files/directories still exist in src/atof/")
    print("Next steps:")
    print("1. Update imports in all files")
    print("2. Update pyproject.toml if needed")
    print("3. Test that all functionality still works")
    print("4. Remove old src/atof/ files after verification")

if __name__ == '__main__':
    reorganize()
