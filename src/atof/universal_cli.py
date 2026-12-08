"""One-time onboarding for supported Copilot clients. No IDE files changed automatically."""
import argparse
import hashlib
import json
import os
import sqlite3
from .universal_security import Registry


def configuration(ide,client_id,port=8081,*,shared=False):
    url=f'http://127.0.0.1:{port}/mcp'
    name='atof-'+client_id
    if ide=='vscode' and shared:
        return {'mcpServers':{name:{'type':'http','url':url,'headers':{'Authorization':'Bearer ${ATOF_MCP_TOKEN_'+hashlib.sha256(client_id.encode()).hexdigest()[:12].upper()+'}'},'tools':['atof_status','atof_read_context']}}}
    if ide=='vscode':
        return {'servers':{name:{'type':'http','url':url,'headers':{'Authorization':'Bearer ${input:atof-'+client_id+'-token}'}}},'inputs':[{'type':'promptString','id':'atof-'+client_id+'-token','description':'ATOF local client credential','password':True}]}
    if ide in ('intellij','eclipse'):
        return {'servers':{name:{'url':url,'requestInit':{'headers':{'Authorization':'Bearer REPLACE_WITH_ATOF_LOCAL_TOKEN'}}}}}
    raise ValueError('Unsupported IDE')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('approve');a.add_argument('--ide',choices=['vscode','intellij','eclipse'],required=True);a.add_argument('--id',required=True);a.add_argument('--workspace',required=True);a.add_argument('--allow',action='append',required=True);a.add_argument('--port',type=int,default=8080);a.add_argument('--shared-copilot',action='store_true');a.add_argument('--confirm',action='store_true')
    s=sub.add_parser('serve');s.add_argument('--port',type=int,default=8080)
    r=sub.add_parser('revoke');r.add_argument('--id',required=True)
    sub.add_parser('status')
    m=sub.add_parser('approve-monitoring');m.add_argument('--confirm',action='store_true')
    sub.add_parser('revoke-monitoring')
    args=p.parse_args(argv);registry=Registry()
    if hasattr(args,'port') and not 1<=args.port<=65535:p.error('Invalid port')
    try:
        if args.command=='approve':
            if not args.confirm:p.error('Review the workspace and file allowlist, then specify --confirm')
            token=registry.approve(args.id,args.ide,args.workspace,args.allow)
            print('One-time ATOF client credential (private; never commit, share, redirect or log):\n'+token)
            print('Merge this credential-free template into the correct personal MCP configuration:\n'+json.dumps(configuration(args.ide,args.id,args.port,shared=args.shared_copilot),indent=2))
        elif args.command=='revoke':print('Revoked' if registry.revoke(args.id) else 'Not found')
        elif args.command=='status':print(json.dumps(registry.status(),indent=2))
        elif args.command=='approve-monitoring':
            if not args.confirm:p.error('Review cross-workspace activity consent, then specify --confirm')
            from .monitoring import approve
            print('Private monitoring credential (expires in 8 hours; never log or share):\n'+approve(registry))
        elif args.command=='revoke-monitoring':
            from .monitoring import revoke
            revoke(registry);print('Monitoring consent revoked')
        else:
            os.environ.setdefault('ATOF_ANALYTICS_ENABLED','1')
            import uvicorn
            uvicorn.run('atof.universal:combined_app',factory=True,host='127.0.0.1',port=args.port,access_log=False,proxy_headers=False)
        return 0
    except (ValueError,OSError,sqlite3.Error):
        print('ATOF operation failed. Check workspace, unique client ID, private registry and service port. No credentials logged.')
        return 1

if __name__=='__main__':raise SystemExit(main())
