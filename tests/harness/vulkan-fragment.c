/* Render a producer and consumer through an RGBA32F sampled image. */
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

#define CHECK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) { \
    fprintf(stderr, "%s failed: %d\n", #call, (int)r_); goto cleanup; } } while (0)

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

static int module(VkDevice device, const char *path, VkShaderModule *result)
{
    FILE *file = fopen(path, "rb");
    long size;
    uint32_t *code = NULL;
    int ok = 0;
    if (!file || fseek(file, 0, SEEK_END) || (size = ftell(file)) <= 0
        || size % 4 || fseek(file, 0, SEEK_SET) || !(code = malloc((size_t)size))
        || fread(code, 1, (size_t)size, file) != (size_t)size)
        goto done;
    VkShaderModuleCreateInfo info = { .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = (size_t)size, .pCode = code };
    ok = vkCreateShaderModule(device, &info, NULL, result) == VK_SUCCESS;
done:
    if (!ok) fprintf(stderr, "Cannot load shader module %s\n", path);
    if (file) fclose(file);
    free(code);
    return ok;
}

static uint32_t memory_type(VkPhysicalDevice physical, uint32_t bits, VkMemoryPropertyFlags flags)
{
    VkPhysicalDeviceMemoryProperties properties;
    vkGetPhysicalDeviceMemoryProperties(physical, &properties);
    for (uint32_t i = 0; i < properties.memoryTypeCount; ++i)
        if ((bits & (1u << i)) && (properties.memoryTypes[i].propertyFlags & flags) == flags)
            return i;
    return UINT32_MAX;
}

// Value filling the marker mip level.
#define MIP_MARKER 8.0f

int main(int argc, char **argv)
{
    VkInstance instance = VK_NULL_HANDLE;
    VkDevice device = VK_NULL_HANDLE;
    VkImage image[3] = {0};
    VkDeviceMemory image_memory[3] = {0}, buffer_memory = VK_NULL_HANDLE;
    VkImageView view[3] = {0};
    VkImageView mip_view = VK_NULL_HANDLE;
    VkRenderPass render[2] = {0};
    VkFramebuffer framebuffer[2] = {0};
    VkPipeline pipeline[2] = {0};
    VkShaderModule shaders[3] = {0};
    VkBuffer buffer = VK_NULL_HANDLE;
    VkSampler sampler = VK_NULL_HANDLE;
    VkDescriptorSetLayout descriptor_layout = VK_NULL_HANDLE;
    VkDescriptorPool descriptor_pool = VK_NULL_HANDLE;
    VkPipelineLayout layout = VK_NULL_HANDLE;
    VkCommandPool command_pool = VK_NULL_HANDLE;
    VkQueryPool query_pool = VK_NULL_HANDLE;
    VkFence fence = VK_NULL_HANDLE;
    VkPhysicalDevice *devices = NULL;
    VkQueueFamilyProperties *families = NULL;
    void *mapped = NULL;
    int status = 1, submitted = 0;
    const char *timing = getenv("SCANLINE_VULKAN_TIMESTAMPS");
    int timestamps = timing && strcmp(timing, "1") == 0;
    // Gives the source a second mip level holding MIP_MARKER, so reads above level zero show.
    const char *marker = getenv("SCANLINE_VULKAN_MIP_MARKER");
    int mip_marker = marker && strcmp(marker, "1") == 0;
    if (timing && strcmp(timing, "0") != 0 && !timestamps) {
        fprintf(stderr, "SCANLINE_VULKAN_TIMESTAMPS must be 0 or 1\n"); return 1;
    }
    if (argc != 6 && argc != 7 && argc != 9 && argc != 10) {
        fprintf(stderr, "Usage: vulkan-fragment VERT WRITER READER ROWS DEVICE_INDEX [BUFFER_WORDS [SOURCE_WIDTH SOURCE_ROWS [TIMING_COPY]]]\n");
        return 1;
    }
    int timing_copy = argc == 10;
    if (timing_copy && strcmp(argv[9], "1") != 0) {
        fprintf(stderr, "TIMING_COPY must be 1\n"); return 1;
    }
    uint32_t rows, requested, buffer_words, source_width = 64u, source_rows = 1u;
    if (!parse_uint(argv[4], &rows) || !rows || rows > 4096) {
        fprintf(stderr, "Invalid row count\n"); return 1;
    }
    if (!parse_uint(argv[5], &requested)) { fprintf(stderr, "Invalid device index\n"); return 1; }
    uint32_t output_words = rows * 11u * 4u;
    buffer_words = output_words;
    if ((argc >= 7 && (!parse_uint(argv[6], &buffer_words) || buffer_words < output_words
                       || buffer_words > 4194304u))) {
        fprintf(stderr, "Invalid storage buffer word count\n"); return 1;
    }
    if (argc >= 9 && (!parse_uint(argv[7], &source_width) || !source_width
                      || !parse_uint(argv[8], &source_rows) || !source_rows)) {
        fprintf(stderr, "Invalid source image size\n"); return 1;
    }
    if (timing_copy && source_width < 64) {
        fprintf(stderr, "Timing copy requires at least 64 source texels\n"); return 1;
    }
    // Beam characterization options, all off by default. FULL_MIPS gives the source a complete
    // mip chain filled by linear blits; LINEAR selects linear sampling; SETUP_WORDS uploads a
    // 3 x 1 setup texture from twelve input words at that offset, as the second sampler.
    const char *full_env = getenv("SCANLINE_VULKAN_FULL_MIPS");
    int full_mips = full_env && strcmp(full_env, "1") == 0;
    const char *linear_env = getenv("SCANLINE_VULKAN_LINEAR");
    int linear = linear_env && strcmp(linear_env, "1") == 0;
    const char *setup_env = getenv("SCANLINE_VULKAN_SETUP_WORDS");
    int use_setup = setup_env && *setup_env;
    uint32_t setup_words = 0, full_levels = 1;
    if (use_setup && (!parse_uint(setup_env, &setup_words) || setup_words + 12u > buffer_words)) {
        fprintf(stderr, "SCANLINE_VULKAN_SETUP_WORDS must fit twelve words in the input buffer\n");
        return 1;
    }
    if ((use_setup && timing_copy) || (full_mips && mip_marker)) {
        fprintf(stderr, "Setup upload, timing copy and mip marker are mutually exclusive\n"); return 1;
    }
    if (full_mips) {
        if (argc < 9) { fprintf(stderr, "FULL_MIPS requires a source image size\n"); return 1; }
        uint32_t longest = source_width > source_rows ? source_width : source_rows;
        for (uint32_t size = longest; size > 1; size >>= 1) ++full_levels;
    }
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) == -1 || _setmode(_fileno(stdout), _O_BINARY) == -1) {
        fprintf(stderr, "Cannot enable binary streams\n"); return 1;
    }
#endif
    VkApplicationInfo application = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "Scanline Classic fragment test", .apiVersion = VK_API_VERSION_1_0 };
    VkInstanceCreateInfo instance_info = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &application };
    CHECK(vkCreateInstance(&instance_info, NULL, &instance));
    uint32_t count = 0;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, NULL));
    if (!count || !(devices = calloc(count, sizeof(*devices)))) { fprintf(stderr, "No Vulkan devices\n"); goto cleanup; }
    CHECK(vkEnumeratePhysicalDevices(instance, &count, devices));
    uint32_t selected = UINT32_MAX, eligible = 0;
    for (uint32_t i = 0; i < count; ++i) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(devices[i], &p);
        if (p.deviceType != VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
            && p.deviceType != VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU) continue;
        ++eligible;
        if (requested == UINT32_MAX || requested == i) selected = i;
    }
    if (selected == UINT32_MAX || (requested == UINT32_MAX && eligible != 1)) {
        fprintf(stderr, "Select a GPU index explicitly; found %u eligible GPUs\n", eligible); goto cleanup;
    }
    VkPhysicalDevice physical = devices[selected];
    VkPhysicalDeviceProperties properties;
    VkPhysicalDeviceFeatures available;
    VkFormatProperties format;
    vkGetPhysicalDeviceProperties(physical, &properties);
    vkGetPhysicalDeviceFeatures(physical, &available);
    vkGetPhysicalDeviceFormatProperties(physical, VK_FORMAT_R32G32B32A32_SFLOAT, &format);
    fprintf(stderr, "Vulkan GPU %u: %s; vendor=%04x device=%04x driver=%u api=%u.%u.%u\n",
        selected, properties.deviceName, properties.vendorID, properties.deviceID, properties.driverVersion,
        VK_VERSION_MAJOR(properties.apiVersion), VK_VERSION_MINOR(properties.apiVersion),
        VK_VERSION_PATCH(properties.apiVersion));
    VkFormatFeatureFlags needed = VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT | VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT;
    if (!available.shaderFloat64 || (format.optimalTilingFeatures & needed) != needed
        || rows > properties.limits.maxImageDimension2D
        || source_width > properties.limits.maxImageDimension2D
        || source_rows > properties.limits.maxImageDimension2D) {
        fprintf(stderr, "Required FP64 or RGBA32F image support unavailable\n"); goto cleanup;
    }
    uint32_t family_count = 0, family = UINT32_MAX;
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &family_count, NULL);
    families = calloc(family_count, sizeof(*families));
    if (!families) { fprintf(stderr, "Cannot allocate queue families\n"); goto cleanup; }
    vkGetPhysicalDeviceQueueFamilyProperties(physical, &family_count, families);
    for (uint32_t i = 0; i < family_count; ++i)
        if (families[i].queueCount && (families[i].queueFlags & VK_QUEUE_GRAPHICS_BIT)) { family = i; break; }
    if (family == UINT32_MAX) { fprintf(stderr, "No graphics queue\n"); goto cleanup; }
    if (timestamps && !families[family].timestampValidBits) {
        fprintf(stderr, "Graphics queue does not support timestamps\n"); goto cleanup;
    }
    float priority = 1.0f;
    VkDeviceQueueCreateInfo queue_info = { .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = family, .queueCount = 1, .pQueuePriorities = &priority };
    VkPhysicalDeviceFeatures features = { .shaderFloat64 = VK_TRUE };
    VkDeviceCreateInfo device_info = { .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue_info, .pEnabledFeatures = &features };
    CHECK(vkCreateDevice(physical, &device_info, NULL, &device));
    VkQueue queue;
    vkGetDeviceQueue(device, family, 0, &queue);
    if (timestamps) {
        VkQueryPoolCreateInfo query_info = { .sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO,
            .queryType = VK_QUERY_TYPE_TIMESTAMP, .queryCount = 2 };
        CHECK(vkCreateQueryPool(device, &query_info, NULL, &query_pool));
    }
    VkDeviceSize output_size = (VkDeviceSize)output_words * sizeof(uint32_t);
    VkDeviceSize size = (VkDeviceSize)buffer_words * sizeof(uint32_t);
    VkBufferCreateInfo buffer_info = { .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = size,
        .usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT | VK_BUFFER_USAGE_TRANSFER_DST_BIT
            | VK_BUFFER_USAGE_TRANSFER_SRC_BIT };
    CHECK(vkCreateBuffer(device, &buffer_info, NULL, &buffer));
    VkMemoryRequirements requirements;
    vkGetBufferMemoryRequirements(device, buffer, &requirements);
    uint32_t type = memory_type(physical, requirements.memoryTypeBits,
        VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    if (type == UINT32_MAX) { fprintf(stderr, "No coherent host buffer memory\n"); goto cleanup; }
    VkMemoryAllocateInfo alloc = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = requirements.size, .memoryTypeIndex = type };
    CHECK(vkAllocateMemory(device, &alloc, NULL, &buffer_memory));
    CHECK(vkBindBufferMemory(device, buffer, buffer_memory, 0));
    CHECK(vkMapMemory(device, buffer_memory, 0, size, 0, &mapped));
    if (fread(mapped, 1, (size_t)size, stdin) != (size_t)size) {
        fprintf(stderr, "Incomplete fragment input\n"); goto cleanup;
    }
    for (int i = 0; i < 2; ++i) {
        VkImageCreateInfo image_info = { .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
            .imageType = VK_IMAGE_TYPE_2D, .format = VK_FORMAT_R32G32B32A32_SFLOAT,
            .extent = {i == 0 ? source_width : 11u, i == 0 ? source_rows : rows, 1},
            .mipLevels = i == 0 && full_mips ? full_levels : i == 0 && mip_marker ? 2u : 1u,
            .arrayLayers = 1,
            .samples = VK_SAMPLE_COUNT_1_BIT, .tiling = VK_IMAGE_TILING_OPTIMAL,
            .usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT
                | (i == 0 ? VK_IMAGE_USAGE_SAMPLED_BIT : VK_IMAGE_USAGE_TRANSFER_SRC_BIT)
                | (i == 0 && timing_copy ? VK_IMAGE_USAGE_TRANSFER_SRC_BIT : 0)
                | (i == 0 && (mip_marker || full_mips) ? VK_IMAGE_USAGE_TRANSFER_DST_BIT : 0)
                | (i == 0 && full_mips ? VK_IMAGE_USAGE_TRANSFER_SRC_BIT : 0),
            .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED };
        CHECK(vkCreateImage(device, &image_info, NULL, &image[i]));
        vkGetImageMemoryRequirements(device, image[i], &requirements);
        type = memory_type(physical, requirements.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        if (type == UINT32_MAX) { fprintf(stderr, "No device-local image memory\n"); goto cleanup; }
        alloc.allocationSize = requirements.size; alloc.memoryTypeIndex = type;
        CHECK(vkAllocateMemory(device, &alloc, NULL, &image_memory[i]));
        CHECK(vkBindImageMemory(device, image[i], image_memory[i], 0));
        VkImageViewCreateInfo view_info = { .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
            .image = image[i], .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = VK_FORMAT_R32G32B32A32_SFLOAT,
            .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } };
        CHECK(vkCreateImageView(device, &view_info, NULL, &view[i]));
        if (i == 0 && (mip_marker || full_mips)) {
            view_info.subresourceRange.levelCount = full_mips ? full_levels : 2;
            CHECK(vkCreateImageView(device, &view_info, NULL, &mip_view));
        }
        VkAttachmentDescription attachment = { .format = VK_FORMAT_R32G32B32A32_SFLOAT,
            .samples = VK_SAMPLE_COUNT_1_BIT, .loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
            .storeOp = VK_ATTACHMENT_STORE_OP_STORE, .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
            .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED,
            .finalLayout = i == 0 && !full_mips ? VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL
                : VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL };
        VkAttachmentReference reference = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
        VkSubpassDescription subpass = { .pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS,
            .colorAttachmentCount = 1, .pColorAttachments = &reference };
        // With a full mip chain, level zero is read by blits before any shader sees it.
        VkSubpassDependency dependency = { .srcSubpass = 0, .dstSubpass = VK_SUBPASS_EXTERNAL,
            .srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
            .dstStageMask = i == 0 ? (full_mips ? VK_PIPELINE_STAGE_TRANSFER_BIT
                : VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT) : VK_PIPELINE_STAGE_TRANSFER_BIT,
            .srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT,
            .dstAccessMask = i == 0 ? (full_mips ? VK_ACCESS_TRANSFER_READ_BIT
                : VK_ACCESS_SHADER_READ_BIT) : VK_ACCESS_TRANSFER_READ_BIT };
        VkRenderPassCreateInfo render_info = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO,
            .attachmentCount = 1, .pAttachments = &attachment, .subpassCount = 1, .pSubpasses = &subpass,
            .dependencyCount = 1, .pDependencies = &dependency };
        CHECK(vkCreateRenderPass(device, &render_info, NULL, &render[i]));
        VkFramebufferCreateInfo frame_info = { .sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO,
            .renderPass = render[i], .attachmentCount = 1, .pAttachments = &view[i],
            .width = i == 0 ? source_width : 11u,
            .height = i == 0 ? source_rows : rows, .layers = 1 };
        CHECK(vkCreateFramebuffer(device, &frame_info, NULL, &framebuffer[i]));
    }
    if (timing_copy || use_setup) {
        VkImageCreateInfo image_info = { .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
            .imageType = VK_IMAGE_TYPE_2D, .format = VK_FORMAT_R32G32B32A32_SFLOAT,
            .extent = {use_setup ? 3u : 64u, 1, 1}, .mipLevels = 1, .arrayLayers = 1,
            .samples = VK_SAMPLE_COUNT_1_BIT, .tiling = VK_IMAGE_TILING_OPTIMAL,
            .usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
            .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED };
        CHECK(vkCreateImage(device, &image_info, NULL, &image[2]));
        vkGetImageMemoryRequirements(device, image[2], &requirements);
        type = memory_type(physical, requirements.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        if (type == UINT32_MAX) { fprintf(stderr, "No device-local timing image memory\n"); goto cleanup; }
        alloc.allocationSize = requirements.size; alloc.memoryTypeIndex = type;
        CHECK(vkAllocateMemory(device, &alloc, NULL, &image_memory[2]));
        CHECK(vkBindImageMemory(device, image[2], image_memory[2], 0));
        VkImageViewCreateInfo view_info = { .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
            .image = image[2], .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = VK_FORMAT_R32G32B32A32_SFLOAT,
            .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } };
        CHECK(vkCreateImageView(device, &view_info, NULL, &view[2]));
    }
    VkFilter filter = linear || full_mips ? VK_FILTER_LINEAR : VK_FILTER_NEAREST;
    VkSamplerCreateInfo sampler_info = { .sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO,
        .magFilter = filter, .minFilter = filter,
        .mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST, .addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
        .addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, .addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
        .maxLod = full_mips ? (float)(full_levels - 1) : mip_marker ? 1.0f : 0.0f };
    CHECK(vkCreateSampler(device, &sampler_info, NULL, &sampler));
    VkDescriptorSetLayoutBinding bindings[3] = {
        { .binding = 0, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .descriptorCount = 1,
          .stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT },
        { .binding = 1, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .descriptorCount = 1,
          .stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT },
        { .binding = 2, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .descriptorCount = 1,
          .stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT }
    };
    VkDescriptorSetLayoutCreateInfo descriptor_info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 3, .pBindings = bindings };
    CHECK(vkCreateDescriptorSetLayout(device, &descriptor_info, NULL, &descriptor_layout));
    VkDescriptorPoolSize pools[2] = {{VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1}, {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 2}};
    VkDescriptorPoolCreateInfo pool_info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = 1, .poolSizeCount = 2, .pPoolSizes = pools };
    CHECK(vkCreateDescriptorPool(device, &pool_info, NULL, &descriptor_pool));
    VkDescriptorSetAllocateInfo set_info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool = descriptor_pool, .descriptorSetCount = 1, .pSetLayouts = &descriptor_layout };
    VkDescriptorSet set;
    CHECK(vkAllocateDescriptorSets(device, &set_info, &set));
    VkDescriptorBufferInfo buffer_descriptor = { buffer, 0, size };
    VkDescriptorImageInfo image_descriptors[2] = {
        { sampler, mip_marker || full_mips ? mip_view : view[0], VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL },
        { sampler, timing_copy || use_setup ? view[2] : mip_marker || full_mips ? mip_view : view[0],
          VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL }
    };
    VkWriteDescriptorSet writes[3] = {
        { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = 0,
          .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, .pBufferInfo = &buffer_descriptor },
        { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = 1,
          .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = &image_descriptors[0] },
        { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = 2,
          .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = &image_descriptors[1] }
    };
    vkUpdateDescriptorSets(device, 3, writes, 0, NULL);
    VkPipelineLayoutCreateInfo layout_info = { .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1, .pSetLayouts = &descriptor_layout };
    CHECK(vkCreatePipelineLayout(device, &layout_info, NULL, &layout));
    for (int i = 0; i < 3; ++i) if (!module(device, argv[i + 1], &shaders[i])) goto cleanup;
    VkPipelineVertexInputStateCreateInfo vertex = { .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO };
    VkPipelineInputAssemblyStateCreateInfo assembly = { .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
        .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST };
    VkViewport viewport = { 0, 0, 11, (float)rows, 0, 1 };
    VkRect2D scissor = { {0, 0}, {11, (uint32_t)rows} };
    VkPipelineViewportStateCreateInfo viewport_info = { .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,
        .viewportCount = 1, .pViewports = &viewport, .scissorCount = 1, .pScissors = &scissor };
    VkPipelineRasterizationStateCreateInfo raster = { .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO,
        .polygonMode = VK_POLYGON_MODE_FILL, .cullMode = VK_CULL_MODE_NONE,
        .frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE, .lineWidth = 1.0f };
    VkPipelineMultisampleStateCreateInfo multisample = { .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
        .rasterizationSamples = VK_SAMPLE_COUNT_1_BIT };
    VkPipelineColorBlendAttachmentState blend_attachment = { .colorWriteMask = 15 };
    VkPipelineColorBlendStateCreateInfo blend = { .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,
        .attachmentCount = 1, .pAttachments = &blend_attachment };
    for (int i = 0; i < 2; ++i) {
        viewport.width = (float)(i == 0 ? source_width : 11u);
        viewport.height = (float)(i == 0 ? source_rows : rows);
        scissor.extent.width = i == 0 ? source_width : 11u;
        scissor.extent.height = i == 0 ? source_rows : rows;
        VkPipelineShaderStageCreateInfo stages[2] = {
            { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT,
              .module = shaders[0], .pName = "main" },
            { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT,
              .module = shaders[i + 1], .pName = "main" }
        };
        VkGraphicsPipelineCreateInfo pipeline_info = { .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
            .stageCount = 2, .pStages = stages, .pVertexInputState = &vertex, .pInputAssemblyState = &assembly,
            .pViewportState = &viewport_info, .pRasterizationState = &raster, .pMultisampleState = &multisample,
            .pColorBlendState = &blend, .layout = layout, .renderPass = render[i], .subpass = 0 };
        CHECK(vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &pipeline_info, NULL, &pipeline[i]));
    }
    VkCommandPoolCreateInfo command_pool_info = { .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex = family };
    CHECK(vkCreateCommandPool(device, &command_pool_info, NULL, &command_pool));
    VkCommandBufferAllocateInfo command_info = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool = command_pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1 };
    VkCommandBuffer command;
    CHECK(vkAllocateCommandBuffers(device, &command_info, &command));
    VkCommandBufferBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT };
    CHECK(vkBeginCommandBuffer(command, &begin));
    if (timestamps) vkCmdResetQueryPool(command, query_pool, 0, 2);
    if (mip_marker) {
        VkImageMemoryBarrier barrier = { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
            .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
            .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED, .newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
            .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
            .image = image[0], .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 1, 1, 0, 1} };
        vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
            0, 0, NULL, 0, NULL, 1, &barrier);
        VkClearColorValue value = { .float32 = {MIP_MARKER, MIP_MARKER, MIP_MARKER, MIP_MARKER} };
        vkCmdClearColorImage(command, image[0], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &value, 1,
            &barrier.subresourceRange);
        barrier.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; barrier.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
        barrier.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        barrier.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
            0, 0, NULL, 0, NULL, 1, &barrier);
    }
    if (use_setup) {
        VkImageMemoryBarrier upload = { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
            .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
            .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED, .newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
            .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
            .image = image[2], .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1} };
        vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
            0, 0, NULL, 0, NULL, 1, &upload);
        VkBufferImageCopy setup_region = { .bufferOffset = (VkDeviceSize)setup_words * 4u,
            .imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .imageExtent = {3, 1, 1} };
        vkCmdCopyBufferToImage(command, buffer, image[2], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1,
            &setup_region);
        upload.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; upload.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
        upload.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        upload.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
            0, 0, NULL, 0, NULL, 1, &upload);
    }
    for (int i = 0; i < 2; ++i) {
        if (timestamps && i == 1)
            vkCmdWriteTimestamp(command, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, query_pool, 0);
        VkRenderPassBeginInfo render_begin = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO,
            .renderPass = render[i], .framebuffer = framebuffer[i],
            .renderArea = {{0, 0}, {i == 0 ? source_width : 11u, i == 0 ? source_rows : rows}} };
        vkCmdBeginRenderPass(command, &render_begin, VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline[i]);
        vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_GRAPHICS, layout, 0, 1, &set, 0, NULL);
        vkCmdDraw(command, 3, 1, 0, 0);
        vkCmdEndRenderPass(command);
        if (i == 0 && full_mips) {
            // Each level is the linear blit of the level above it; level zero is the pass output.
            uint32_t src_w = source_width, src_h = source_rows;
            for (uint32_t level = 1; level < full_levels; ++level) {
                uint32_t dst_w = src_w > 1u ? src_w / 2u : 1u, dst_h = src_h > 1u ? src_h / 2u : 1u;
                VkImageMemoryBarrier to_dst = { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
                    .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
                    .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED, .newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                    .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                    .image = image[0], .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, level, 1, 0, 1} };
                vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                    0, 0, NULL, 0, NULL, 1, &to_dst);
                VkImageBlit blit = { .srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, level - 1, 0, 1},
                    .srcOffsets = {{0, 0, 0}, {(int32_t)src_w, (int32_t)src_h, 1}},
                    .dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, level, 0, 1},
                    .dstOffsets = {{0, 0, 0}, {(int32_t)dst_w, (int32_t)dst_h, 1}} };
                vkCmdBlitImage(command, image[0], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                    image[0], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &blit, VK_FILTER_LINEAR);
                VkImageMemoryBarrier to_src = to_dst;
                to_src.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; to_src.dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
                to_src.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
                to_src.newLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
                vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                    0, 0, NULL, 0, NULL, 1, &to_src);
                src_w = dst_w; src_h = dst_h;
            }
            VkImageMemoryBarrier ready = { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
                .srcAccessMask = VK_ACCESS_TRANSFER_READ_BIT, .dstAccessMask = VK_ACCESS_SHADER_READ_BIT,
                .oldLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, .newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .image = image[0], .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, full_levels, 0, 1} };
            vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
                0, 0, NULL, 0, NULL, 1, &ready);
        }
        if (i == 0 && timing_copy) {
            VkImageMemoryBarrier barriers[2] = {
                { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
                  .srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, .dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT,
                  .oldLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, .newLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                  .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                  .image = image[0], .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1} },
                { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
                  .srcAccessMask = 0, .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
                  .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED, .newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                  .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                  .image = image[2], .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1} }
            };
            vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                0, 0, NULL, 0, NULL, 2, barriers);
            VkImageCopy timing_region = { .srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1},
                .dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .extent = {64, 1, 1} };
            vkCmdCopyImage(command, image[0], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                image[2], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &timing_region);
            for (int j = 0; j < 2; ++j) {
                barriers[j].srcAccessMask = j == 0 ? VK_ACCESS_TRANSFER_READ_BIT : VK_ACCESS_TRANSFER_WRITE_BIT;
                barriers[j].dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
                barriers[j].oldLayout = j == 0 ? VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL : VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
                barriers[j].newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
            }
            vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
                0, 0, NULL, 0, NULL, 2, barriers);
        }
        if (timestamps && i == 1)
            vkCmdWriteTimestamp(command, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, query_pool, 1);
    }
    VkBufferMemoryBarrier before_copy = { .sType = VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_SHADER_READ_BIT, .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT,
        .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .buffer = buffer, .offset = 0, .size = output_size };
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
        0, 0, NULL, 1, &before_copy, 0, NULL);
    VkBufferImageCopy copy = { .imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1},
        .imageExtent = {11, (uint32_t)rows, 1} };
    vkCmdCopyImageToBuffer(command, image[1], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, buffer, 1, &copy);
    VkBufferMemoryBarrier after_copy = before_copy;
    after_copy.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; after_copy.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
        0, 0, NULL, 1, &after_copy, 0, NULL);
    CHECK(vkEndCommandBuffer(command));
    VkFenceCreateInfo fence_info = { .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
    CHECK(vkCreateFence(device, &fence_info, NULL, &fence));
    VkSubmitInfo submit = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &command };
    CHECK(vkQueueSubmit(queue, 1, &submit, fence)); submitted = 1;
    CHECK(vkWaitForFences(device, 1, &fence, VK_TRUE, UINT64_C(10000000000))); submitted = 0;
    if (timestamps) {
        uint64_t times[2];
        CHECK(vkGetQueryPoolResults(device, query_pool, 0, 2, sizeof(times), times, sizeof(times[0]),
            VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT));
        uint32_t valid_bits = families[family].timestampValidBits;
        uint64_t mask = valid_bits == 64 ? UINT64_MAX : (UINT64_C(1) << valid_bits) - 1;
        fprintf(stderr, "GPU fragment pass nanoseconds: %.0f\n",
            (double)((times[1] - times[0]) & mask) * properties.limits.timestampPeriod);
    }
    if (fwrite(mapped, 1, (size_t)output_size, stdout) != (size_t)output_size || fflush(stdout)) {
        fprintf(stderr, "Cannot write fragment results\n"); goto cleanup;
    }
    status = 0;
cleanup:
    free(devices); free(families);
    if (submitted) return status;
    if (mapped) vkUnmapMemory(device, buffer_memory);
    if (fence) vkDestroyFence(device, fence, NULL);
    if (query_pool) vkDestroyQueryPool(device, query_pool, NULL);
    if (command_pool) vkDestroyCommandPool(device, command_pool, NULL);
    for (int i = 0; i < 2; ++i) {
        if (pipeline[i]) vkDestroyPipeline(device, pipeline[i], NULL);
        if (framebuffer[i]) vkDestroyFramebuffer(device, framebuffer[i], NULL);
        if (render[i]) vkDestroyRenderPass(device, render[i], NULL);
        if (view[i]) vkDestroyImageView(device, view[i], NULL);
        if (image[i]) vkDestroyImage(device, image[i], NULL);
        if (image_memory[i]) vkFreeMemory(device, image_memory[i], NULL);
    }
    if (view[2]) vkDestroyImageView(device, view[2], NULL);
    if (image[2]) vkDestroyImage(device, image[2], NULL);
    if (image_memory[2]) vkFreeMemory(device, image_memory[2], NULL);
    for (int i = 0; i < 3; ++i) if (shaders[i]) vkDestroyShaderModule(device, shaders[i], NULL);
    if (layout) vkDestroyPipelineLayout(device, layout, NULL);
    if (descriptor_pool) vkDestroyDescriptorPool(device, descriptor_pool, NULL);
    if (descriptor_layout) vkDestroyDescriptorSetLayout(device, descriptor_layout, NULL);
    if (mip_view) vkDestroyImageView(device, mip_view, NULL);
    if (sampler) vkDestroySampler(device, sampler, NULL);
    if (buffer) vkDestroyBuffer(device, buffer, NULL);
    if (buffer_memory) vkFreeMemory(device, buffer_memory, NULL);
    if (device) vkDestroyDevice(device, NULL);
    if (instance) vkDestroyInstance(instance, NULL);
    return status;
}
