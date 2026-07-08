import struct
import sys


class Chart:

    def __init__(self, chartReader):
        #45 repeating, could be time marker?
        #Followed by an event flag, and then a parameter.

        newFormat = False
        #First, identify the chart format.
        if chartReader[16] == 69:
            newFormat = True
        elif chartReader[12] == 69:
            newFormat = False
        else:
            print("Chart format not supported.")
            exit()

        #Events
        #01 = Visible note.
        #02 = Sample change.
        #03 = BG Track start.
        #04 = BPM Change
        #05 = Meter info. param=denominator value=numerator
        #06 = End of song
        #07 = BGM event
        #08 = Timing window info.
        #10 = ?
        #11 = ?

        events = []
        byteOffset = 0
        while True:
            offset = struct.unpack("<i", chartReader[byteOffset:byteOffset+4])[0]
            byteOffset += 5
            event = chartReader[byteOffset]
            byteOffset += 1
            if event == 6:
                events.append((offset, event, 0, 0, False))
                break

            joined = chartReader[byteOffset:byteOffset+2]
            byteOffset += 2
            if event == 2 or event == 7 or event == 4:
                #Flip endianness
                joined = bytearray(joined)
                joined.reverse()
                joined = joined.hex()

                param = int(joined[-3:], 16)
                value = int(joined[:1], 16)
            else:
                param, value = joined

            longnote = False
                
            if newFormat:
                longnote = struct.unpack("<i", chartReader[byteOffset:byteOffset+4])[0]
                byteOffset += 4
                if longnote == 0:
                    longnote = False

            events.append((offset, event, param, value, longnote))

        # added 2 addtl columns on the end for big popkun l and r
        sampleColumns = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]

        bpm = 0
        bpmTransitions = []
        bpmLow = None
        bpmHigh = None
        
        playEvents = []
        uniq = []

        notecount = 0
        for event in events:
            offset, eventType, param, value, longnote = event

            # if longnote is not False:
            #     print(offset, eventType, param, value, longnote)

            if eventType == 7 or eventType == 2:
                if param not in uniq:
                    uniq.append(param)

            if eventType == 1:
                #Visible note.
                if param < len(sampleColumns):
                    playEvents.append([offset, sampleColumns[param]])
                
                if longnote is not False:
                    notecount += 2
                else:
                    notecount += 1
            elif eventType == 2:
                #Sample change
                sampleColumns[value] = param-1
            elif eventType == 3:
                #Start BG track.
                playEvents.append([offset, 0])
            elif eventType == 4:
                #Tempo change.
                bpm = param
                if bpmLow is None or bpm < bpmLow:
                    bpmLow = bpm
                    
                if bpmHigh is None or bpm > bpmHigh:
                    bpmHigh = bpm
                    
                bpmTransitions.append(bpm)
            elif eventType == 7:
                #BGM Sound
                playEvents.append([offset, param-1])

        self.bpm = bpmTransitions
        self.bpmLow = bpmLow
        self.bpmHigh = bpmHigh
        self.notecount = notecount

if __name__ == "__main__":
    path = sys.argv[1]

    reader = open(path, "rb").read()
    chart = Chart(reader)

    print(chart.bpm)
    print(chart.notecount)