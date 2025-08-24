The current project is used to build firmware for e200 board.

Makefile in the top folder (plutosdr-fw) help build the whole firmware and individual components like antsdr_dma driver.

deploy_firmware.sh help to deploy built firmware to the board.
Currently the driver didn't install when boot (need to fix) so we have to use deploy_module.sh to deploy the driver, but it does help deploy the firmware for test quicker than rebuild the whole firmware if the driver is included as built-in.

The main purpose is to stream data from PL to PS side using DMA, then send to PC using UDP.
A driver is made for that (antsdr_dma.c) in linux/drivers/misc/antsdr_dma folder. The process as follow:
1. The FPGA side (PL side) generates 403 words (403 x 4 bytes) in pulse mode = 1, and 53 words (53 x 4 bytes) in pulse mode = 0. Long and short frames both have a header 0xFFFFFFFE (or 0xFEFFFFFF in little endian), followed by payload data, a frame counter, and footer as 0xFFFFFFFF. The driver must check for the header and footer present and extract frame (400 words long frame) and 50 words short frame and pack and send via udp.
2. The driver automatically configures UDP streaming to 192.168.1.125:12288 by default. This can be changed via IOCTL commands if needed.
3. The udp packet is limited to 1400 bytes as MTU is only 1500 bytes. So long frame is break up into 2 udp packet. The PC app (PC_app/antsdr_control_RF.py) will have to reassemble the frame.
4. The antsdr_control_RF.py will extract frame and read plot the data, each word is one cell value. The app also have some GUI control to control pulse mode, tdd mode and setup the drivers.
