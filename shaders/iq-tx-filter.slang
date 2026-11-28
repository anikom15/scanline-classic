#version 450

// Filename: iq-tx-filter.slang
//
// Copyright (C) 2026 W. M. Martinez

#pragma name IQTxFilter
#pragma format R16G16_SFLOAT

#define IQ_TX_STAGE
#include "iq-rf-filter-common.inc"

#pragma stage vertex
#include "cv-iq-vertex.inc"

#pragma stage fragment
#include "iq-rf-filter-fragment.inc"
