#!/usr/bin/env python
"""
Update imports after project reorganization.
Maps old import paths to new paths.
"""

import re
from pathlib import Path

# Import mapping - old path -> new path
IMPORT_MAPPINGS = {
    # Core imports
    'from atof.core.service': 'from atof.core.service',
    'from .core.service': 'from .core.service',
    'import atof.core.service': 'import atof.core.service',
    
    'from atof.core.orchestrator': 'from atof.core.orchestrator',
    'from .core.orchestrator': 'from .core.orchestrator',
    
    'from atof.core.planner': 'from atof.core.planner',
    'from .core.planner': 'from .core.planner',
    
    'from atof.core.analyzer': 'from atof.core.analyzer',
    'from .core.analyzer': 'from .core.analyzer',
    
    'from atof.core.models': 'from atof.core.models',
    'from .core.models': 'from .core.models',
    
    'from atof.core.registry': 'from atof.core.registry',
    'from .core.registry': 'from .core.registry',
    
    'from atof.core.detection': 'from atof.core.detection',
    'from .core.detection': 'from .core.detection',
    
    # Optimizer imports
    'from atof.optimizers.native_runtime': 'from atof.optimizers.native_runtime',
    'from atof.optimizers.review_runtime': 'from atof.optimizers.review_runtime',
    'from atof.optimizers.application': 'from atof.optimizers.application',
    'from atof.optimizers.fidelity': 'from atof.optimizers.fidelity',
    'from atof.optimizers.measurement': 'from atof.optimizers.measurement',
    'from atof.optimizers.delivery': 'from atof.optimizers.delivery',
    'from atof.optimizers.adapter_policy': 'from atof.optimizers.adapter_policy',
    'from atof.optimizers.adapters': 'from atof.optimizers.adapters',
    'from atof.optimizers.structured': 'from atof.optimizers.structured',
    'from atof.optimizers.hybrid': 'from atof.optimizers.hybrid',
    'from atof.optimizers.universal_bridge': 'from atof.optimizers.universal_bridge',
    
    # MCP imports
    'from atof.mcp.mcp_server': 'from atof.mcp.mcp_server',
    'from atof.mcp.mcp_setup': 'from atof.mcp.mcp_setup',
    'from atof.mcp.mcp_smoke': 'from atof.mcp.mcp_smoke',
    
    # Integration imports
    'from atof.integrations.ide': 'from atof.integrations.ide',
    'from atof.integrations.universal': 'from atof.integrations.universal',
    'from atof.integrations.universal_cli': 'from atof.integrations.universal_cli',
    'from atof.integrations.universal_onboard': 'from atof.integrations.universal_onboard',
    'from atof.integrations.browser': 'from atof.integrations.browser',
    'from atof.integrations.codex_gateway': 'from atof.integrations.codex_gateway',
    'from atof.integrations.agent_capabilities': 'from atof.integrations.agent_capabilities',
    'from atof.integrations.feature_state': 'from atof.integrations.feature_state',
    
    # Authentication imports
    'from atof.integrations.universal_security': 'from atof.authentication.universal_security',
    'from atof.authentication.control': 'from atof.authentication.control',
    
    # Telemetry imports
    'from atof.telemetry.analytics': 'from atof.telemetry.analytics',
    'from atof.telemetry.matched_usage': 'from atof.telemetry.matched_usage',
    'from atof.telemetry.copilot_usage': 'from atof.telemetry.copilot_usage',
    'from atof.telemetry.benchmark': 'from atof.telemetry.benchmark',
    'from atof.telemetry.benchmark_cli': 'from atof.telemetry.benchmark_cli',
    
    # API imports
    'from atof.api.api': 'from atof.api.api.api',
    'from atof.api.cli': 'from atof.api.api.cli',
    'from atof.api.premodel': 'from atof.api.api.premodel',
    'from atof.api.readiness': 'from atof.api.api.readiness',
    'from atof.api.verify_platform': 'from atof.api.api.verify_platform',
    'from atof.api.verify_structured': 'from atof.api.api.verify_structured',
    
    # Engines
    'from atof.optimizers.engines': 'from atof.optimizers.engines',
    'from .engines': 'from .engines',  # Keep relative imports in optimizers/
}

def update_file(file_path):
    """Update imports in a single file."""
    try:
        content = file_path.read_text(encoding='utf-8')
        original_content = content
        
        for old_import, new_import in IMPORT_MAPPINGS.items():
            # Use word boundaries to avoid partial replacements
            pattern = re.escape(old_import)
            content = re.sub(pattern, new_import, content)
        
        if content != original_content:
            file_path.write_text(content, encoding='utf-8')
            return True
        return False
    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return False

def update_all_imports():
    """Update imports in all Python files."""
    root = Path('.')
    updated_count = 0
    
    print("Updating imports across all Python files...")
    print("=" * 80)
    
    for py_file in root.glob('**/*.py'):
        # Skip venv and cache
        if '.venv' in py_file.parts or '__pycache__' in py_file.parts:
            continue
        
        if update_file(py_file):
            print(f"Updated: {py_file}")
            updated_count += 1
    
    print("=" * 80)
    print(f"Updated imports in {updated_count} files")

if __name__ == '__main__':
    update_all_imports()
