#ifndef PLANTAR_TEST_THREAD_H_
#define PLANTAR_TEST_THREAD_H_

/*
 * Start the Plantar Test Consumer Thread.
 *
 * Returns:
 * 0        = thread started
 * -ENOMEM  = thread creation failed
 */
int plantar_test_thread_start(void);

#endif /* PLANTAR_TEST_THREAD_H_ */