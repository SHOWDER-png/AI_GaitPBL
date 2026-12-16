/*
 * Timing configuration for the gait node. The ONLY place where sampling rates,
 * thread priorities and stack sizes are defined.
 *
 * Starting values: measure on real hardware and tune.
 */
#ifndef SYSTEM_CONFIG_H_
#define SYSTEM_CONFIG_H_

/* ---- Sampling Rates ---- */
#define IMU_SAMPLE_RATE_HZ 100
#define FSR_SAMPLE_RATE_HZ 100
#define BLE_SEND_RATE_HZ   100

/* ---- Sampling Intervals ---- */
#define IMU_INTERVAL_MS (1000 / IMU_SAMPLE_RATE_HZ)
#define FSR_INTERVAL_MS (1000 / FSR_SAMPLE_RATE_HZ)
#define BLE_INTERVAL_MS (1000 / BLE_SEND_RATE_HZ)

/* ---- Queue Configuration ---- */
#define FSR_QUEUE_DEPTH 20
#define DATA_QUEUE_DEPTH FSR_QUEUE_DEPTH

/* ---- Thread Priorities ---- */
/* Lower number = higher priority */
#define IMU_THREAD_PRIORITY 4
#define FSR_THREAD_PRIORITY 5
#define BLE_THREAD_PRIORITY 6

/* ---- Thread Stack Sizes ---- */
#define IMU_STACK_SIZE 4096
#define FSR_STACK_SIZE 4096
#define BLE_STACK_SIZE 2048

#endif /* SYSTEM_CONFIG_H_ */