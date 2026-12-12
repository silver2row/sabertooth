# sabertooth
Getting Things Going! Here is the info. for grabbing pysabertooth from https://github.com/MomsFriendlyRobotCompany/pysabertooth. There is a license and permission to use their software.
The MIT license states that their software can be distributed and used freely as long as you show off their MIT license on their software product. This should come in handy in case they get 
angry or upset b/c of the lack of license agreements being met.

...

# So...
I am basically using the BBGW, a Motor Bridge Cape, and a Sabertooth 2 x 12 V 1.00 to make some motors move. You can find the BBGW by searching online for BeagleBone Green Wireless. Seeed Studio 
produced it by their association w/ BeagleBoard.org. The Motor Bridge Cape has since been shelved by some for its unavailability w/ recent times.

...

I am going to attempt to, w/ this ongoing project, use a Flask application to promote Python software that makes an HTML page command our motors. If you have any doubts, please pitch in and
let me know your take on this subject. 

...

# For starters!
Here is the starter software in Python from the link I shared above. I found this software on their GitHub.com page online. 

    from pysabertooth import Sabertooth

    saber = Sabertooth('/dev/tty.usbserial', baudrate=115200, address=128, timeout=0.1)

    # drive(number, speed)
    # number: 1-2
    # speed: -100 - 100

    saber.drive(1, 50)
    saber.drive(2, -75)
    saber.stop()

So...

I have changed the software to suit my needs and the set up I currently have on my BBGW to better acquiant myself w/ how this software runs.

    from pysabertooth import Sabertooth
    from time import sleep

    saber = Sabertooth("/dev/ttyS2", baudrate=9600, address=128, timeout=0.1)
    # /dev/ttyS2 is UART2 on the BBGW or other am335x related boards...

    saber.drive(1, 85)
    saber.drive(2, 85)
    saber.stop()
    sleep(15)

    saber.drive(1, -60)
    saber.drive(2, -60)
    sleep(5)

    saber.stop()
    saber.close()    

# This software!

From above, the software uses the library pysabertooth. I then imported time to use time.sleep to keep my motors turning for a period of time. The fourth line, that was changed due to reasons on 
the Linux board, the BBGW, is done to suit the UART capabilities of the board at /dev/ttyS2 for UART2 but TXD only. I slowed the baudrate down to set it as a packetized serial connection from the Sabertooth
2 x 12. The address, if you read over the packetized serial section of the Sabertooth 2 x 12 documentation, states that the address at 128 w/ switches one and two up can be used w/ that
specific baudrate.

...

DimensionEngineering.com is where you can purchase one of these boards w/ the Atmel AVR chip and caps. You, on this board, will get two DC motor outputs, four inputs (two of which are 5v and GND), 
and a switch that allows you to manage the chip addresses for different uses, i.e. PWM, UART, ADC, and etc...

# Now...

    On your BBGW w/ Motor Bridge Cape attached, utilize the P9 header. 
    Use your UART2 pins, P9_21 respectively, w/ leads attached (GND and UART)
    to the S1 screw connector on the Sabertooth.

# Okay and Moving Forward!

    Once things are connnected:

test it out...

And if you are looking for a pure python3 implementation of the library, check out the files in:

`https://github.com/silver2row/sabertooth/tree/master/src/Flask_Types_Source`

There you can find and test termios and other Flask types of data for procuring movement...
