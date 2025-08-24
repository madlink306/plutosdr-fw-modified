/*
 * AD9361 DAC Bypass Header
 * 
 * Function declarations for AD9361 DAC bypass functionality
 */

#ifndef AD9361_DAC_BYPASS_H
#define AD9361_DAC_BYPASS_H

#include <linux/types.h>

/* Forward declaration */
struct ad9361_rf_phy;

/* DAC Bypass control functions */
int ad9361_enable_pl_dac_bypass(struct ad9361_rf_phy *phy, bool enable);
bool ad9361_get_pl_dac_bypass_status(struct ad9361_rf_phy *phy);
int ad9361_dac_bypass_init(struct ad9361_rf_phy *phy);
void ad9361_dac_bypass_exit(void);

/* IOCTL commands for userspace control */
#define ANTSDR_IOC_SET_DAC_BYPASS    _IOW('a', 0x05, int)
#define ANTSDR_IOC_GET_DAC_BYPASS    _IOR('a', 0x06, int)

#endif /* AD9361_DAC_BYPASS_H */
