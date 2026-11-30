#!/usr/bin/env python3
"""Offline saved-plan checks for subnet mapping; never calls AWS or applies."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

source = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="vpc-association-mapping-") as tmp:
    target = Path(tmp) / "vpc"
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(".terraform", ".git", ".terraform.lock.hcl", "__pycache__"))
    (target / "provider_override.tf").write_text('terraform {\n required_providers {\n aws = {source="hashicorp/aws", version="6.68.0"}\n }\n}\n')
    env = dict(os.environ, TF_DATA_DIR=str(target / ".terraform"), AWS_EC2_METADATA_DISABLED="true")
    subprocess.run(["terraform", "init", "-backend=false", "-input=false"], cwd=target, env=env, check=True)
    subprocess.run(["terraform", "validate"], cwd=target, env=env, check=True)
    subprocess.run(["terraform", "test", "-test-directory=tests", "-no-color"], cwd=target, env=env, check=True)
    # Use a fake local VPC/table state so IDs are known in a real read-only plan.
    # Terraform 1.9 mocks intentionally leave computed IDs unknown at plan time.
    (target / 'provider_override.tf').write_text('''terraform {
      required_providers { aws = {source="hashicorp/aws", version="6.68.0"} }
    }
    provider "aws" {
      region="us-east-2"
      access_key="hermetic"
      secret_key="hermetic"
      skip_credentials_validation=true
      skip_requesting_account_id=true
      skip_metadata_api_check=true
    }
    ''')
    schemas = json.loads(subprocess.check_output(['terraform', 'providers', 'schema', '-json'], cwd=target, env=env))['provider_schemas']['registry.terraform.io/hashicorp/aws']['resource_schemas']
    resources = []
    def seed(kind, name, attrs):
        resources.append({'mode':'managed', 'type':kind, 'name':name,
                          'provider':'provider["registry.terraform.io/hashicorp/aws"]',
                          'instances':[{'index_key':i, 'schema_version':schemas[kind]['version'],
                                        'attributes':value, 'sensitive_attributes':[]} for i,value in enumerate(attrs)]})
    seed('aws_vpc','this',[{'id':'vpc-00000000000000001','cidr_block':'10.0.0.0/16','instance_tenancy':'default'}])
    for kind in ('private','database'):
        seed('aws_route_table',kind,[{'id':f'rtb-{kind}-{i}', 'vpc_id':'vpc-00000000000000001', 'tags':{}, 'tags_all':{}} for i in range(3)])
    state = {'version':4,'terraform_version':'1.9.8','serial':1,
             'lineage':'00000000-0000-0000-0000-000000000001','outputs':{},'resources':resources}
    base = {'name':'test','cidr':'10.0.0.0/16', 'azs':['us-east-2a','us-east-2b','us-east-2c'],
            'private_subnets':['10.0.100.0/24','10.0.101.0/24','10.0.102.0/24'],
            'public_subnets':['10.0.10.0/24','10.0.11.0/24','10.0.12.0/24'],
            'database_subnets':['10.0.20.0/24','10.0.21.0/24','10.0.22.0/24'],
            'create_database_subnet_route_table':True,'enable_nat_gateway':True,
            'manage_default_network_acl':False,'manage_default_route_table':False,'manage_default_security_group':False,
            'reuse_nat_ips':True,'external_nat_ip_ids':['eipalloc-original','eipalloc-b','eipalloc-c']}
    for name, single, override, separate_db, db_internet in [('default-single',True,None,True,False),('default-multi',False,None,True,False),('reverse-stage',False,True,True,False),('shared-db-default',False,None,False,False),('shared-db-reverse',False,True,False,False),('database-internet',False,None,True,True)]:
        case_state=dict(state,resources=[r for r in state['resources'] if separate_db or not (r['type']=='aws_route_table' and r['name']=='database')])
        (target/'terraform.tfstate').write_text(json.dumps(case_state))
        (target/'test.tfvars.json').write_text(json.dumps(dict(base,single_nat_gateway=single,
              one_nat_gateway_per_az=not single,single_nat_gateway_subnet_associations=override,create_database_subnet_route_table=separate_db,create_database_internet_gateway_route=db_internet)))
        subprocess.run(['terraform','plan','-refresh=false','-input=false','-var-file=test.tfvars.json',f'-out={name}.tfplan'],cwd=target,env=env,check=True,stdout=subprocess.DEVNULL)
        plan=json.loads(subprocess.check_output(['terraform','show','-json',f'{name}.tfplan'],cwd=target,env=env))
        values={r['address']:r['values'] for r in plan['planned_values']['root_module']['resources']}
        for kind in ('private','database'):
            for i in range(3):
                table_kind=kind if kind=='private' or separate_db else 'private'
                first=single or override or (kind=='database' and separate_db and db_internet)
                expected=f'rtb-{table_kind}-{0 if first else i}'
                assert values[f'aws_route_table_association.{kind}[{i}]']['route_table_id']==expected, name
        assert len([a for a in values if a.startswith('aws_nat_gateway.this[')])==(1 if single else 3)
        assert not any(a.startswith('aws_eip.nat[') for a in values)
        assert values['aws_nat_gateway.this[0]']['allocation_id']=='eipalloc-original'
        print(name+': real saved plan mapping, NAT count and original allocation verified')
