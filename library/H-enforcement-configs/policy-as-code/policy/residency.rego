# Conftest policy: infrastructure resources must be in Australian regions (NFR-ARC-02, gate GTE-RES-01).
# STATUS: run locally with Conftest 0.71.1; its tests are in residency_test.rego (`conftest verify --policy policy`).
#
# Use it on the compiled template, so default parameter values are seen too:
#   az bicep build --file infra/main.bicep --stdout | conftest test --policy policy -
#
# The allowed regions must match allowed_azure_regions in governance/standards/technology-radar.yaml.
package main

import rego.v1

# "global" is the location Azure uses for resources that have no region.
allowed_regions := {"australiaeast", "australiasoutheast", "australiacentral", "australiacentral2", "global"}

# Every resource in the template, including those inside nested deployments (Bicep modules
# compile to nested deployments, with their resources under properties.template.resources).
all_resources contains resource if {
	walk(input, [path, value])
	path[count(path) - 1] == "resources"
	some resource in value
	is_object(resource)
}

# A resource with a literal location outside the allowed set.
deny contains message if {
	some resource in all_resources
	is_string(resource.location)
	not is_template_expression(resource.location)
	location := normalise(resource.location)
	not allowed_regions[location]
	message := sprintf("%s '%s' is in region '%s', which is outside Australia", [resource.type, resource.name, resource.location])
}

# A location parameter whose default value is outside the allowed set.
deny contains message if {
	some name, parameter in input.parameters
	contains(lower(name), "location")
	is_string(parameter.defaultValue)
	not is_template_expression(parameter.defaultValue)
	location := normalise(parameter.defaultValue)
	not allowed_regions[location]
	message := sprintf("parameter '%s' defaults to region '%s', which is outside Australia", [name, parameter.defaultValue])
}

# "Australia East" and "australiaeast" are the same region.
normalise(location) := lower(replace(location, " ", ""))

# "[parameters('location')]" is an expression, resolved at deploy time; Azure Policy covers that case.
is_template_expression(value) if startswith(value, "[")
