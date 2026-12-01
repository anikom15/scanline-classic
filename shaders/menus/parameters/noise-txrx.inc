#pragma parameter TXRX_NOISE_HEADER " —— Noise: Transmission —— " 0.0 0.0 0.0 0.0

#pragma parameter TXRX_NOISE_FEEDBACK_DB "Feedback (dB)" -38.0 -98.0 0.0 1.0
#pragma parameter TXRX_NOISE_XTALK_DB "Crosstalk (dB)" -50.0 -98.0 0.0 1.0

#ifdef SEND_IQ_DOMAIN
#pragma parameter RF_TXRX_NOISE_FEEDBACK_DB "RF feedback (dB)" -38.0 -98.0 0.0 1.0
#pragma parameter RF_TXRX_NOISE_XTALK_DB "RF crosstalk (dB)" -50.0 -98.0 0.0 1.0
#endif
