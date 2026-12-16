/*
 * Plantar Test Consumer
 *
 * Reads samples from the shared plantar queue.
 * Reports:
 * - Total samples received
 * - Sampling rate
 * - Queue read errors
 * - Invalid samples
 */

#include <zephyr/kernel.h>
#include <stdio.h>
#include <errno.h>
#include <stdint.h>

#include "data/data_queue.h"
#include "data/gait_data.h"
#include "plantar/plantar_test_thread.h"
#include "system/system_config.h"

#define REPORT_INTERVAL_MS 1000
static K_THREAD_STACK_DEFINE(
    plantar_test_stack,
    FSR_STACK_SIZE
);

static struct k_thread plantar_test_thread_data;
static void plantar_test_thread_fn(
    void *p1,
    void *p2,
    void *p3
)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);
    uint32_t total_received = 0;
    uint32_t interval_received = 0;
    uint32_t queue_errors = 0;
    uint32_t invalid_samples = 0;
    uint32_t last_report = k_uptime_get_32();
    printf("\n[PLANTAR TEST] Consumer started\n");
    while (1) {
        struct plantar_sample sample;
        /*
         * Wait for a sample.
         * Timeout allows periodic reporting even if no data arrives.
         */
        int rc = data_queue_get_plantar(
            &sample,
            K_MSEC(100)
        );
        if (rc == 0) {
            total_received++;
            interval_received++;
            /* Validate timestamp */
            bool valid = (sample.timestamp_ms != 0);
            /* Validate all six ADC channels */
            for (int i = 0; i < PLANTAR_CHANNELS; i++) {
                if (sample.fsr[i] > 4095) {
                    valid = false;}}
            if (!valid) {
                invalid_samples++;}
        } else if (rc != -EAGAIN) {
            queue_errors++;}
        uint32_t now = k_uptime_get_32();
        if ((uint32_t)(now - last_report) >= REPORT_INTERVAL_MS) {
            uint32_t elapsed = now - last_report;
            uint32_t rate =
                (interval_received * 1000U) / elapsed;
            printf("\n[PLANTAR TEST]\n");
            printf("Samples received: %u\n",
                   total_received);
            printf("Sampling rate: %u Hz\n",
                   rate);
            printf("Queue errors: %u\n",
                   queue_errors);
            printf("Invalid samples: %u\n",
                   invalid_samples);
            interval_received = 0;
            last_report = now;
        }
    }
}

int plantar_test_thread_start(void)
{
    k_tid_t tid = k_thread_create(
        &plantar_test_thread_data,
        plantar_test_stack,
        K_THREAD_STACK_SIZEOF(plantar_test_stack),
        plantar_test_thread_fn,
        NULL,
        NULL,
        NULL,
        FSR_THREAD_PRIORITY + 1,
        0,
        K_NO_WAIT);
    if (tid == NULL) {
        return -ENOMEM;}
    k_thread_name_set(tid, "plantar_test");
    return 0;
}