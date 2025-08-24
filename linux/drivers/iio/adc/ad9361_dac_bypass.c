/*
 * AD9361 DAC Bypass Implementation
 * 
 * This module implements DAC bypass functionality to feed PL-generated I/Q
 * signals directly to the AD9361 DAC, controlled via GPIO and userspace.
 */

#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/of.h>
#include <linux/gpio/consumer.h>
#include <linux/spi/spi.h>
#include <linux/iio/iio.h>

#include "ad9361.h"  // Assuming this header exists with AD9361 definitions

/* DAC Bypass GPIO controller structure */
struct ad9361_dac_bypass {
    struct device *dev;
    struct ad9361_rf_phy *phy;
    struct gpio_desc *ctrl_enable_gpio;
    struct gpio_desc *ctrl_mode_gpio;
    bool bypass_enabled;
    bool initialized;
};

static struct ad9361_dac_bypass dac_bypass_ctrl;

/* Function to control FPGA-side loopback (declared in ad9361.h) */
extern void ad9361_hdl_loopback(struct ad9361_rf_phy *phy, bool enable);

/**
 * ad9361_enable_pl_dac_bypass - Enable/disable PL DAC bypass mode
 * @phy: AD9361 PHY structure
 * @enable: true to enable bypass, false to disable
 *
 * Returns: 0 on success, negative error code on failure
 */
int ad9361_enable_pl_dac_bypass(struct ad9361_rf_phy *phy, bool enable)
{
    struct ad9361_dac_bypass *bypass = &dac_bypass_ctrl;
    int ret = 0;

    if (!bypass->initialized) {
        dev_err(&phy->spi->dev, "DAC bypass not initialized\n");
        return -ENODEV;
    }

    dev_info(&phy->spi->dev, "%s PL DAC bypass\n", enable ? "Enabling" : "Disabling");

    if (enable) {
        /* Enable PL DAC bypass mode */
        
        /* Step 1: Disable normal FPGA loopback */
        ad9361_hdl_loopback(phy, false);
        
        /* Step 2: Configure AD9361 for external DAC input */
        /* This may require specific register settings depending on implementation */
        
        /* Step 3: Set GPIO controls for bypass mode */
        gpiod_set_value(bypass->ctrl_mode_gpio, 1);    /* Set bypass mode */
        gpiod_set_value(bypass->ctrl_enable_gpio, 1);  /* Enable bypass */
        
        bypass->bypass_enabled = true;
        
    } else {
        /* Disable PL DAC bypass mode */
        
        /* Step 1: Disable GPIO controls */
        gpiod_set_value(bypass->ctrl_enable_gpio, 0);  /* Disable bypass */
        gpiod_set_value(bypass->ctrl_mode_gpio, 0);    /* Normal mode */
        
        /* Step 2: Return to normal operation */
        /* Reset any AD9361 registers if needed */
        
        bypass->bypass_enabled = false;
    }

    dev_info(&phy->spi->dev, "PL DAC bypass %s\n", enable ? "enabled" : "disabled");
    return ret;
}
EXPORT_SYMBOL(ad9361_enable_pl_dac_bypass);

/**
 * ad9361_get_pl_dac_bypass_status - Get current bypass status
 * @phy: AD9361 PHY structure
 *
 * Returns: true if bypass is enabled, false otherwise
 */
bool ad9361_get_pl_dac_bypass_status(struct ad9361_rf_phy *phy)
{
    return dac_bypass_ctrl.bypass_enabled;
}
EXPORT_SYMBOL(ad9361_get_pl_dac_bypass_status);

/**
 * ad9361_dac_bypass_init - Initialize DAC bypass functionality
 * @phy: AD9361 PHY structure
 *
 * Returns: 0 on success, negative error code on failure
 */
int ad9361_dac_bypass_init(struct ad9361_rf_phy *phy)
{
    struct device *dev = &phy->spi->dev;
    struct ad9361_dac_bypass *bypass = &dac_bypass_ctrl;
    int ret = 0;

    bypass->dev = dev;
    bypass->phy = phy;
    bypass->bypass_enabled = false;

    /* Get GPIO descriptors from device tree */
    bypass->ctrl_enable_gpio = devm_gpiod_get_optional(dev, "dac-bypass-enable", GPIOD_OUT_LOW);
    if (IS_ERR(bypass->ctrl_enable_gpio)) {
        dev_err(dev, "Failed to get DAC bypass enable GPIO\n");
        return PTR_ERR(bypass->ctrl_enable_gpio);
    }

    bypass->ctrl_mode_gpio = devm_gpiod_get_optional(dev, "dac-bypass-mode", GPIOD_OUT_LOW);
    if (IS_ERR(bypass->ctrl_mode_gpio)) {
        dev_err(dev, "Failed to get DAC bypass mode GPIO\n");
        return PTR_ERR(bypass->ctrl_mode_gpio);
    }

    if (!bypass->ctrl_enable_gpio || !bypass->ctrl_mode_gpio) {
        dev_info(dev, "DAC bypass GPIOs not found in device tree - feature disabled\n");
        return 0;  /* Not an error, just feature not available */
    }

    /* Initialize GPIOs to disabled state */
    gpiod_set_value(bypass->ctrl_enable_gpio, 0);
    gpiod_set_value(bypass->ctrl_mode_gpio, 0);

    bypass->initialized = true;
    dev_info(dev, "AD9361 DAC bypass initialized successfully\n");

    return ret;
}
EXPORT_SYMBOL(ad9361_dac_bypass_init);

/**
 * ad9361_dac_bypass_exit - Cleanup DAC bypass functionality
 */
void ad9361_dac_bypass_exit(void)
{
    struct ad9361_dac_bypass *bypass = &dac_bypass_ctrl;

    if (bypass->initialized) {
        /* Ensure bypass is disabled */
        if (bypass->bypass_enabled && bypass->phy) {
            ad9361_enable_pl_dac_bypass(bypass->phy, false);
        }
        
        bypass->initialized = false;
        memset(bypass, 0, sizeof(*bypass));
    }
}
EXPORT_SYMBOL(ad9361_dac_bypass_exit);

/* Module information */
MODULE_DESCRIPTION("AD9361 DAC Bypass Control");
MODULE_AUTHOR("ANTSDR Team");
MODULE_LICENSE("GPL v2");
