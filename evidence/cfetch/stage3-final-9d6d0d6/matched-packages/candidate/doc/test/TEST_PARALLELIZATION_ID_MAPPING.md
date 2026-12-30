# Milestone 2 unittest ID mapping

The original inventory is retained in
[TEST_PARALLELIZATION_INVENTORY.json](TEST_PARALLELIZATION_INVENTORY.json).
For the two split modules, each old ID maps to the ID in the corresponding
package having the same method name. Method names are unique within each package.
The complete old-to-new pairs are in
[TEST_PARALLELIZATION_ID_MAPPING.json](TEST_PARALLELIZATION_ID_MAPPING.json).
All other baseline IDs are unchanged. The regression test
`test_split_ids_map_to_baseline_without_omissions` verifies this mapping
against the recorded inventory and rejects duplicate or missing cases.

The original `VulkanConsumerPrecisionTests` contains storage and raster cases.
The moved methods now belong to `VulkanFamicomPrecisionTests`,
`VulkanFieldRatePrecisionTests`, `VulkanPresentationPrecisionTests`,
`VulkanDeskewClampPrecisionTests`, or `VulkanSamplingPrecisionTests`.
The original `VulkanTimingTextureTests` contains transport cases; setup
contracts moved to `VulkanTimingSetupTests`, and phase/raster consumers to
`VulkanTimingPhaseRasterTests`. These classes live in subject-specific modules
under `tests/shader_tests/`. Find the precise new ID in the mapping.
