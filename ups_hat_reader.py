#!/usr/bin/env python3
"""
UPS HAT (E) Battery Reader for Raspberry Pi 5
Reads battery data via I2C and provides it through Flask API
"""

import smbus2
import time
import struct

class UPSHAT:
    def __init__(self):
        self.bus = smbus2.SMBus(1)  # I2C bus 1 for Raspberry Pi 5
        self.addr = 0x36  # UPS HAT (E) I2C address
        
    def read_voltage(self):
        """Read battery voltage in volts"""
        try:
            read = self.bus.read_word_data(self.addr, 2)
            swapped = struct.unpack("<H", struct.pack(">H", read))[0]
            voltage = swapped * 1.25 / 1000 / 16
            return round(voltage, 2)
        except:
            return 0.0
    
    def read_capacity(self):
        """Read battery capacity percentage"""
        try:
            read = self.bus.read_word_data(self.addr, 4)
            swapped = struct.unpack("<H", struct.pack(">H", read))[0]
            capacity = swapped / 256
            return int(capacity)
        except:
            return 0
    
    def is_charging(self):
        """Check if battery is charging"""
        try:
            # Read charging status from register
            read = self.bus.read_word_data(self.addr, 0x06)
            swapped = struct.unpack("<H", struct.pack(">H", read))[0]
            # Bit 9 indicates charging status
            return bool(swapped & 0x0200)
        except:
            return False
    
    def is_power_connected(self):
        """Check if AC power is connected"""
        try:
            read = self.bus.read_word_data(self.addr, 0x06)
            swapped = struct.unpack("<H", struct.pack(">H", read))[0]
            # Bit 8 indicates power connected
            return bool(swapped & 0x0100)
        except:
            return False
    
    def get_battery_data(self):
        """Get all battery data as dictionary"""
        return {
            'percentage': self.read_capacity(),
            'voltage': self.read_voltage(),
            'is_charging': self.is_charging(),
            'power_connected': self.is_power_connected(),
            'timestamp': time.time()
        }

if __name__ == '__main__':
    # Test the UPS HAT reader
    ups = UPSHAT()
    
    print("UPS HAT (E) Battery Monitor")
    print("-" * 40)
    
    while True:
        data = ups.get_battery_data()
        print(f"\rBattery: {data['percentage']}% | "
              f"Voltage: {data['voltage']}V | "
              f"Charging: {'Yes' if data['is_charging'] else 'No'} | "
              f"Power: {'Connected' if data['power_connected'] else 'Disconnected'}", end='')
        time.sleep(2)
