/*
 * Plantar Thread
 *
 * Producer:
 * - Mock mode: generate simulated FSR data.
 * - Hardware mode: read real FSR402 through ADS7128.
 *
 * Both modes use the same plantar_sample structure
 * and the same shared plantar queue.
 */

#include <zephyr/kernel.h>
#include <stdio.h>
#include <errno.h>
#include <stdint.h>

#include "data/data_queue.h"
#include "data/gait_data.h"
#include "plantar/fsr402.h"
#include "plantar/plantar_thread.h"
#include "system/system_config.h"

#ifdef CONFIG_GAIT_MOCK_DATA
#include "mock/mock_signal.h"
#endif

static K_THREAD_STACK_DEFINE(fsr_stack, FSR_STACK_SIZE);
static struct k_thread fsr_thread_data;

static uint32_t dropped_samples;

static void plantar_thread_fn(void *p1, void *p2, void *p3)
{
    ARG_UNUSED(p1);
    ARG_UNUSED(p2);
    ARG_UNUSED(p3);

    int64_t next = k_uptime_get();

    printf("[PLANTAR] Producer started\n");
    printf("[PLANTAR] Sampling rate: %d Hz\n",
           FSR_SAMPLE_RATE_HZ);

    while (1) {
        struct plantar_sample ps;
        uint32_t t_ms;
        int rc = 0;

        next += FSR_INTERVAL_MS;
        k_sleep(K_TIMEOUT_ABS_MS(next));

        t_ms = k_uptime_get_32();

#ifdef CONFIG_GAIT_MOCK_DATA

        /* Generate six simulated FSR channels */
        mock_plantar(t_ms, &ps);

#else

        /* Read real ADS7128 ADC data */
        uint16_t raw[FSR402_CHANNEL_COUNT];

        rc = fsr402_read_all(raw);

        if (rc != 0) {
            printf("[PLANTAR] FSR read failed: %d\n", rc);
            continue;
        }

        ps.timestamp_ms = t_ms;

        for (int i = 0; i < PLANTAR_CHANNELS; i++) {
            ps.fsr[i] = raw[i];
        }

#endif

        /* Send sample to shared queue */
        rc = data_queue_put_plantar(&ps, K_NO_WAIT);

        if (rc != 0) {
            struct plantar_sample old;

            dropped_samples++;

            /*
             * Queue full:
             * Drop oldest sample and retry once.
             */
            if (data_queue_get_plantar(&old, K_NO_WAIT) == 0) {
                rc = data_queue_put_plantar(&ps, K_NO_WAIT);
            }

            if (rc != 0) {
                dropped_samples++;
            }
        }
    }
}

int plantar_thread_start(void)
{
    k_tid_t tid = k_thread_create(
        &fsr_thread_data,
        fsr_stack,
        K_THREAD_STACK_SIZEOF(fsr_stack),
        plantar_thread_fn,
        NULL,
        NULL,
        NULL,
        FSR_THREAD_PRIORITY,
        0,
        K_NO_WAIT
    );

    if (tid == NULL) {
        return -ENOMEM;
    }

    k_thread_name_set(tid, "plantar");

    return 0;
}