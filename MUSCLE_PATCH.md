# Association mapping patch

This fork starts at terraform-aws-modules/terraform-aws-vpc v5.1.2, commit `bf9a89bf447a9c866dc0d30486aec5a24dbe2631`. The original Apache-2.0 license and notices are retained.

MUSCLE changes the private and database subnet association expressions in main.tf and adds one optional input in variables.tf. With its default null, behavior follows single_nat_gateway exactly as upstream. Setting single_nat_gateway_subnet_associations=true while single_nat_gateway=false associates the private/database subnets with the first route tables while keeping all existing zonal NATs and route tables allocated. This supports a reviewed migration before a separate cleanup plan. It does not itself verify route readiness or make a complete cutover/rollback safe.

NAT/table counts, resource addresses, route creation and EIP ownership are unchanged. Consumers must pin a full reviewed commit SHA. The muscle branch is the maintained v5.1.2 baseline; master remains the upstream fork branch.

The tests use synthetic local state and Terraform plan/test only, with metadata access disabled and fake credentials. No apply or AWS API is executed. Run `python3 tests/check_association_mapping.py` with Terraform 1.9.8; it pins the test provider to 6.68.0 in its temporary copy.

Validation covers default single and multi NAT, the retained-infrastructure rollback phase, database subnets sharing private tables, and database Internet routing. Removing the private association override fails the rollback mapping check; removing the shared-database override fails the shared-database rollback check. The ordinary input default remains null.
