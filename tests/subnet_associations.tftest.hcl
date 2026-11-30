mock_provider "aws" {}


variables {
  name                               = "nat-ordering-test"
  cidr                               = "10.0.0.0/16"
  azs                                = ["us-east-2a", "us-east-2b", "us-east-2c"]
  private_subnets                    = ["10.0.100.0/24", "10.0.101.0/24", "10.0.102.0/24"]
  public_subnets                     = ["10.0.10.0/24", "10.0.11.0/24", "10.0.12.0/24"]
  database_subnets                   = ["10.0.20.0/24", "10.0.21.0/24", "10.0.22.0/24"]
  create_database_subnet_route_table = true
  enable_nat_gateway                 = true
  reuse_nat_ips                      = true
  external_nat_ip_ids                = ["eipalloc-original", "eipalloc-b", "eipalloc-c"]
}

run "default_single_is_backward_compatible" {
  command = plan
  variables { single_nat_gateway = true }
  assert {
    condition     = length(aws_nat_gateway.this) == 1 && length(aws_route_table.private) == 1 && length(aws_route_table.database) == 1 && length(aws_eip.nat) == 0
    error_message = "Default single-NAT counts and external EIP ownership must stay unchanged."
  }
  assert {
    condition     = aws_nat_gateway.this[0].allocation_id == "eipalloc-original"
    error_message = "The original NAT must retain its external allocation."
  }
}

run "default_multi_is_backward_compatible" {
  command = plan
  variables {
    single_nat_gateway     = false
    one_nat_gateway_per_az = true
  }
  assert {
    condition     = length(aws_nat_gateway.this) == 3 && length(aws_route_table.private) == 3 && length(aws_route_table.database) == 3 && length(aws_eip.nat) == 0
    error_message = "Default per-AZ counts and external EIP ownership must stay unchanged."
  }
  assert {
    condition     = [for n in aws_nat_gateway.this : n.allocation_id] == ["eipalloc-original", "eipalloc-b", "eipalloc-c"]
    error_message = "NATs must keep the original and preallocated EIP mapping."
  }
}

run "rollback_associations_keep_multi_nat_infrastructure" {
  command = plan
  variables {
    single_nat_gateway                     = false
    one_nat_gateway_per_az                 = true
    single_nat_gateway_subnet_associations = true
  }
  assert {
    condition     = length(aws_nat_gateway.this) == 3 && length(aws_route_table.private) == 3 && length(aws_route_table.database) == 3 && length(aws_route.private_nat_gateway) == 3 && length(aws_eip.nat) == 0
    error_message = "The association phase must preserve all NATs, tables, default routes and EIPs."
  }
  assert {
    condition     = [for n in aws_nat_gateway.this : n.allocation_id] == ["eipalloc-original", "eipalloc-b", "eipalloc-c"]
    error_message = "Changing association mapping must preserve NAT EIP assignments."
  }
}
