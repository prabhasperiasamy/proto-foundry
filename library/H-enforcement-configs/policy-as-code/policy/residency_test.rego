# Unit tests for residency.rego, with known-good and known-bad templates.
package main

import rego.v1

test_australian_region_is_allowed if {
	count(deny) == 0 with input as {"resources": [{"type": "Microsoft.Web/sites", "name": "bff", "location": "australiaeast"}]}
}

test_display_name_of_australian_region_is_allowed if {
	count(deny) == 0 with input as {"resources": [{"type": "Microsoft.Web/sites", "name": "bff", "location": "Australia East"}]}
}

test_region_outside_australia_is_denied if {
	count(deny) == 1 with input as {"resources": [{"type": "Microsoft.Storage/storageAccounts", "name": "logs", "location": "eastus"}]}
}

test_expression_location_is_left_to_azure_policy if {
	count(deny) == 0 with input as {"resources": [{"type": "Microsoft.Web/sites", "name": "bff", "location": "[parameters('location')]"}]}
}

test_default_parameter_outside_australia_is_denied if {
	count(deny) == 1 with input as {
		"parameters": {"location": {"type": "string", "defaultValue": "westeurope"}},
		"resources": [],
	}
}

test_region_inside_a_module_is_denied if {
	count(deny) == 1 with input as {"resources": [{
		"type": "Microsoft.Resources/deployments", "name": "storageModule", "location": "australiaeast",
		"properties": {"template": {"resources": [{"type": "Microsoft.Storage/storageAccounts", "name": "logs", "location": "westus2"}]}},
	}]}
}

test_global_resources_are_allowed if {
	count(deny) == 0 with input as {"resources": [{"type": "Microsoft.Network/frontDoors", "name": "edge", "location": "global"}]}
}
