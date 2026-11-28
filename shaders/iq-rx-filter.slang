#version 450

// Filename: iq-rx-filter.slang
//
// Copyright (C) 2026 W. M. Martinez

#pragma name IQRxFilter
#pragma format R16G16_SFLOAT

#include "iq-rf-filter-common.inc"

#pragma stage vertex
#include "cv-iq-vertex.inc"

#pragma stage fragment
#include "iq-rf-filter-fragment.inc"
