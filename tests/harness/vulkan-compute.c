/* Execute a compute shader with one host-visible storage buffer. */
#include <vulkan/vulkan.h>

#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

#define CHECK(call) do { \
    VkResult result_ = (call); \
    if (result_ != VK_SUCCESS) { \
        fprintf(stderr, "%s failed: VkResult %d\n", #call, (int)result_); \
        goto cleanup; \
    } \
} while (0)

static int parse_uint(const char *text, uint32_t *value)
{
    char *end;
    if (!text[0] || strspn(text, "0123456789") != strlen(text))
        return 0;
    errno = 0;
    unsigned long number = strtoul(text, &end, 10);
    if (errno == ERANGE || *end || number > UINT32_MAX)
        return 0;
    *value = (uint32_t)number;
    return 1;
}

int main(int argc, char **argv)
{
    VkInstance instance = VK_NULL_HANDLE;
    VkDevice device = VK_NULL_HANDLE;
    VkBuffer buffer = VK_NULL_HANDLE;
    VkDeviceMemory memory = VK_NULL_HANDLE;
    VkDescriptorSetLayout descriptor_layout = VK_NULL_HANDLE;
    VkDescriptorPool descriptor_pool = VK_NULL_HANDLE;
    VkPipelineLayout pipeline_layout = VK_NULL_HANDLE;
    VkShaderModule shader = VK_NULL_HANDLE;
    VkPipeline pipeline = VK_NULL_HANDLE;
    VkCommandPool command_pool = VK_NULL_HANDLE;
    VkQueryPool query_pool = VK_NULL_HANDLE;
    VkFence fence = VK_NULL_HANDLE;
    VkPhysicalDevice *physical_devices = NULL;
    VkQueueFamilyProperties *families = NULL;
    uint32_t *code = NULL;
    void *mapped = NULL;
    FILE *file = NULL;
    int status = 1;
    int submitted = 0;
    uint32_t words, groups, requested_device;
    uint32_t physical_count = 0, family_count = 0, queue_family = UINT32_MAX;
    uint32_t selected = UINT32_MAX, eligible = 0, memory_type = UINT32_MAX;
    long code_size;
    const char *timing_option = getenv("SCANLINE_VULKAN_TIMESTAMPS");
    int timestamps = timing_option && strcmp(timing_option, "1") == 0;

    if (timing_option && strcmp(timing_option, "0") != 0 && !timestamps) {
        fprintf(stderr, "SCANLINE_VULKAN_TIMESTAMPS must be 0 or 1\n");
        return 1;
    }
    if (argc != 5 || !parse_uint(argv[2], &words) || !words
        || !parse_uint(argv[3], &groups) || !groups
        || !parse_uint(argv[4], &requested_device)) {
        fprintf(stderr, "Usage: vulkan-compute SPIRV WORDS GROUPS DEVICE_INDEX\n");
        return 1;
    }
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) == -1
        || _setmode(_fileno(stdout), _O_BINARY) == -1) {
        fprintf(stderr, "Failed to set binary I/O mode\n");
        return 1;
    }
#endif
    file = fopen(argv[1], "rb");
    if (!file || fseek(file, 0, SEEK_END) || (code_size = ftell(file)) <= 0
        || code_size % 4 || fseek(file, 0, SEEK_SET)) {
        fprintf(stderr, "Cannot read SPIR-V: %s\n", argv[1]);
        goto cleanup;
    }
    code = malloc((size_t)code_size);
    if (!code || fread(code, 1, (size_t)code_size, file) != (size_t)code_size) {
        fprintf(stderr, "Cannot load SPIR-V\n");
        goto cleanup;
    }
    fclose(file);
    file = NULL;

    VkApplicationInfo application = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "Scanline Classic shader test", .apiVersion = VK_API_VERSION_1_0 };
    VkInstanceCreateInfo instance_info = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &application };
    CHECK(vkCreateInstance(&instance_info, NULL, &instance));
    CHECK(vkEnumeratePhysicalDevices(instance, &physical_count, NULL));
    if (!physical_count) {
        fprintf(stderr, "No Vulkan physical devices\n");
        goto cleanup;
    }
    physical_devices = calloc(physical_count, sizeof(*physical_devices));
    if (!physical_devices) {
        fprintf(stderr, "Out of memory enumerating devices\n");
        goto cleanup;
    }
    CHECK(vkEnumeratePhysicalDevices(instance, &physical_count, physical_devices));
    for (uint32_t i = 0; i < physical_count; ++i) {
        VkPhysicalDeviceProperties properties;
        vkGetPhysicalDeviceProperties(physical_devices[i], &properties);
        if (properties.deviceType != VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
            && properties.deviceType != VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU)
            continue;
        ++eligible;
        if (requested_device == i || requested_device == UINT32_MAX)
            selected = i;
    }
    if (selected == UINT32_MAX || (requested_device == UINT32_MAX && eligible != 1)) {
        fprintf(stderr, "Select a physical GPU index explicitly; found %u eligible GPUs\n", eligible);
        goto cleanup;
    }
    VkPhysicalDevice physical = physical_devices[selected];
    VkPhysicalDeviceProperties properties;
    VkPhysicalDeviceFeatures available;
    vkGetPhysicalDeviceProperties(physical, &properties);
    vkGetPhysicalDeviceFeatures(physical, &available);
    fprintf(stderr, "Vulkan GPU %u: %s; vendor=%04x device=%04x driver=%u api=%u.%u.%u\n",
        selected, properties.deviceName, properties.vendorID, properties.deviceID,
        properties.driverVersion, VK_VERSION_MAJOR(properties.apiVersion),
        VK_VERSION_MINOR(properties.apiVersion), VK_VERSION_PATCH(properties.apiVersion));
    if (!available.shaderFloat64) {
        fprintf(stderr, "Selected GPU does not support shaderFloat64\n");
        goto cleanup;
    }
    if (groups > properties.limits.maxComputeWorkGroupCount[0]
        || (VkDeviceSize)words * sizeof(uint32_t) > properties.limits.maxStorageBufferRange) {
        fprintf(stderr, "Requested dispatch or buffer exceeds GPU limits\n");
        goto cleanup;
    }
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &family_count, NULL);
    families = calloc(family_count, sizeof(*families));
    if (!families) {
        fprintf(stderr, "Cannot allocate queue family list\n");
        goto cleanup;
    }
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &family_count, families);
    for (uint32_t i = 0; i < family_count; ++i) {
        if (families[i].queueCount && (families[i].queueFlags & VK_QUEUE_COMPUTE_BIT)) {
            queue_family = i;
            break;
        }
    }
    if (queue_family == UINT32_MAX) {
        fprintf(stderr, "Selected GPU has no compute queue\n");
        goto cleanup;
    }
    if (timestamps && !families[queue_family].timestampValidBits) {
        fprintf(stderr, "Selected compute queue does not support timestamp queries\n");
        goto cleanup;
    }
    float priority = 1.0f;
    VkDeviceQueueCreateInfo queue_info = { .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = queue_family, .queueCount = 1, .pQueuePriorities = &priority };
    VkPhysicalDeviceFeatures enabled = { .shaderFloat64 = VK_TRUE };
    VkDeviceCreateInfo device_info = { .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue_info, .pEnabledFeatures = &enabled };
    CHECK(vkCreateDevice(physical, &device_info, NULL, &device));
    VkQueue queue;
    vkGetDeviceQueue(device, queue_family, 0, &queue);
    if (timestamps) {
        VkQueryPoolCreateInfo query_info = { .sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO,
            .queryType = VK_QUERY_TYPE_TIMESTAMP, .queryCount = 2 };
        CHECK(vkCreateQueryPool(device, &query_info, NULL, &query_pool));
    }

    VkDeviceSize size = (VkDeviceSize)words * sizeof(uint32_t);
    VkBufferCreateInfo buffer_info = { .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size = size, .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
        .sharingMode = VK_SHARING_MODE_EXCLUSIVE };
    CHECK(vkCreateBuffer(device, &buffer_info, NULL, &buffer));
    VkMemoryRequirements requirements;
    VkPhysicalDeviceMemoryProperties memory_properties;
    vkGetBufferMemoryRequirements(device, buffer, &requirements);
    vkGetPhysicalDeviceMemoryProperties(physical, &memory_properties);
    for (uint32_t i = 0; i < memory_properties.memoryTypeCount; ++i) {
        if ((requirements.memoryTypeBits & (1u << i))
            && (memory_properties.memoryTypes[i].propertyFlags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) {
            memory_type = i;
            if (memory_properties.memoryTypes[i].propertyFlags & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)
                break;
        }
    }
    if (memory_type == UINT32_MAX) {
        fprintf(stderr, "No host-visible memory for storage buffer\n");
        goto cleanup;
    }
    VkMemoryAllocateInfo allocation = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = requirements.size, .memoryTypeIndex = memory_type };
    CHECK(vkAllocateMemory(device, &allocation, NULL, &memory));
    CHECK(vkBindBufferMemory(device, buffer, memory, 0));
    CHECK(vkMapMemory(device, memory, 0, VK_WHOLE_SIZE, 0, &mapped));
    if (fread(mapped, sizeof(uint32_t), words, stdin) != words) {
        fprintf(stderr, "Incomplete input buffer\n");
        goto cleanup;
    }
    VkMappedMemoryRange range = { .sType = VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE,
        .memory = memory, .offset = 0, .size = VK_WHOLE_SIZE };
    if (!(memory_properties.memoryTypes[memory_type].propertyFlags & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT))
        CHECK(vkFlushMappedMemoryRanges(device, 1, &range));

    VkDescriptorSetLayoutBinding binding = { .binding = 0,
        .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .descriptorCount = 1,
        .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT };
    VkDescriptorSetLayoutCreateInfo descriptor_info = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 1, .pBindings = &binding };
    CHECK(vkCreateDescriptorSetLayout(device, &descriptor_info, NULL, &descriptor_layout));
    VkDescriptorPoolSize pool_size = { VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1 };
    VkDescriptorPoolCreateInfo pool_info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = 1, .poolSizeCount = 1, .pPoolSizes = &pool_size };
    CHECK(vkCreateDescriptorPool(device, &pool_info, NULL, &descriptor_pool));
    VkDescriptorSetAllocateInfo set_info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool = descriptor_pool, .descriptorSetCount = 1, .pSetLayouts = &descriptor_layout };
    VkDescriptorSet descriptor_set;
    CHECK(vkAllocateDescriptorSets(device, &set_info, &descriptor_set));
    VkDescriptorBufferInfo descriptor_buffer = { .buffer = buffer, .offset = 0, .range = size };
    VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
        .dstSet = descriptor_set, .dstBinding = 0, .descriptorCount = 1,
        .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo = &descriptor_buffer };
    vkUpdateDescriptorSets(device, 1, &write, 0, NULL);
    VkPipelineLayoutCreateInfo layout_info = { .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1, .pSetLayouts = &descriptor_layout };
    CHECK(vkCreatePipelineLayout(device, &layout_info, NULL, &pipeline_layout));
    VkShaderModuleCreateInfo module_info = { .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = (size_t)code_size, .pCode = code };
    CHECK(vkCreateShaderModule(device, &module_info, NULL, &shader));
    VkComputePipelineCreateInfo pipeline_info = { .sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .stage = { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
            .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = shader, .pName = "main" },
        .layout = pipeline_layout };
    CHECK(vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pipeline_info, NULL, &pipeline));
    VkCommandPoolCreateInfo command_pool_info = { .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex = queue_family };
    CHECK(vkCreateCommandPool(device, &command_pool_info, NULL, &command_pool));
    VkCommandBufferAllocateInfo command_info = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool = command_pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1 };
    VkCommandBuffer command;
    CHECK(vkAllocateCommandBuffers(device, &command_info, &command));
    VkCommandBufferBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT };
    CHECK(vkBeginCommandBuffer(command, &begin));
    if (timestamps) {
        vkCmdResetQueryPool(command, query_pool, 0, 2);
        vkCmdWriteTimestamp(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, query_pool, 0);
    }
    vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
    vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline_layout, 0, 1, &descriptor_set, 0, NULL);
    vkCmdDispatch(command, groups, 1, 1);
    if (timestamps)
        vkCmdWriteTimestamp(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, query_pool, 1);
    VkMemoryBarrier barrier = { .sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT };
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
        0, 1, &barrier, 0, NULL, 0, NULL);
    CHECK(vkEndCommandBuffer(command));
    VkFenceCreateInfo fence_info = { .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
    CHECK(vkCreateFence(device, &fence_info, NULL, &fence));
    VkSubmitInfo submit = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO,
        .commandBufferCount = 1, .pCommandBuffers = &command };
    CHECK(vkQueueSubmit(queue, 1, &submit, fence));
    submitted = 1;
    CHECK(vkWaitForFences(device, 1, &fence, VK_TRUE, UINT64_C(10000000000)));
    submitted = 0;
    if (timestamps) {
        uint64_t times[2];
        CHECK(vkGetQueryPoolResults(device, query_pool, 0, 2, sizeof(times), times, sizeof(times[0]),
            VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT));
        uint32_t valid_bits = families[queue_family].timestampValidBits;
        uint64_t mask = valid_bits == 64 ? UINT64_MAX : (UINT64_C(1) << valid_bits) - 1;
        uint64_t ticks = (times[1] - times[0]) & mask;
        fprintf(stderr, "GPU dispatch nanoseconds: %.0f\n", (double)ticks * properties.limits.timestampPeriod);
    }
    if (!(memory_properties.memoryTypes[memory_type].propertyFlags & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT))
        CHECK(vkInvalidateMappedMemoryRanges(device, 1, &range));
    if (fwrite(mapped, sizeof(uint32_t), words, stdout) != words || fflush(stdout)) {
        fprintf(stderr, "Cannot write GPU results\n");
        goto cleanup;
    }
    status = 0;

cleanup:
    if (file) fclose(file);
    free(code);
    free(families);
    free(physical_devices);
    /* A timed-out submission may still be using resources; let process exit
       tear it down rather than destroying in-use Vulkan objects. */
    if (submitted) return status;
    if (mapped) vkUnmapMemory(device, memory);
    if (fence) vkDestroyFence(device, fence, NULL);
    if (command_pool) vkDestroyCommandPool(device, command_pool, NULL);
    if (query_pool) vkDestroyQueryPool(device, query_pool, NULL);
    if (pipeline) vkDestroyPipeline(device, pipeline, NULL);
    if (shader) vkDestroyShaderModule(device, shader, NULL);
    if (pipeline_layout) vkDestroyPipelineLayout(device, pipeline_layout, NULL);
    if (descriptor_pool) vkDestroyDescriptorPool(device, descriptor_pool, NULL);
    if (descriptor_layout) vkDestroyDescriptorSetLayout(device, descriptor_layout, NULL);
    if (buffer) vkDestroyBuffer(device, buffer, NULL);
    if (memory) vkFreeMemory(device, memory, NULL);
    if (device) vkDestroyDevice(device, NULL);
    if (instance) vkDestroyInstance(instance, NULL);
    return status;
}
