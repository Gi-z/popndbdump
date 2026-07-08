from ifstools import IFS
from chart import Chart

import glob
import json
import os
import struct
import sys

# This ugly-ass script works with:
#   - UniLab
#   - Kaimei Riddles
#   - Peace
#   - Usaneko (and omnimix)
#   - Eclale (and omnimix)
#   - Lapistoria (and probably omnimix? Can't find a DLL)
#
#Doesn't work with Sunny Park.
#Maybe worth fixing at some point.

BASE_DIR = r"C:\Bemani\M39\M39-unilab\contents\data\sd"
completeFilenames = [x for x in glob.iglob(BASE_DIR+"\\*\\*.ifs", recursive=True)]
songFiles = {}
for x in completeFilenames:
    key = os.path.basename(x)[:-4]
    songFiles[key] = x
    
DIFFICULTY_TYPES = ["ep", "np", "hp", "op", "bp", "bp"]

FIXES = [
    # ["", "á"],
    ["圉", "ä"],
    # ["", "Ä"],
    # ["", "©"],
    ["圈", "é"],
    ["鵐", "ê"],
    ["鵙", "ə"],
    # ["", "!"],
    ["囿", "♥"],
    ["囿", "♡"],
    ["鶉", "ó"],
    ["鶇", "ö"],
    # ["", "℗"],
    ["鶫", "²"],
    ["鵺", "Ü"],
    # ["", "拍"],

]

def fixName(text):
    for fix in FIXES:
        text = text.replace(fix[0], fix[1])

    return text

BLANK_DIFF = b"\x01\x01\x01\x01"

I_REALLY_WANT = b"\x01\x0E\x13\x26"

QUICK_MASTER = b"\x02\x0A\x17\x01"
QUICK_MASTER_RERATE = b"\x02\x0A\x11\x01"

if len(sys.argv) < 2:
    print("Usage: popnmusicids.py <path to popndll> <output filename>")
    exit(1)
    
data = open(sys.argv[1], "rb").read()
if len(sys.argv) > 2:
    filename = sys.argv[2]
    if filename[-5:] != ".json":
        filename += ".json"
else:
    filename = sys.argv[1][:-4]+".json"

#Earliest I've seen the musicdb so far.
initialOffset = 0x1E0000
#We're looking for the first set of difficulties.
#01 0E 13 26
firstDiffLoc = data.find(I_REALLY_WANT, initialOffset)
if firstDiffLoc == -1:
    print("Can't find first song entry. Exiting.")
    exit(1)

#We found the first OFFSET (location of first known difficulty).
OFFSET = firstDiffLoc

firstBlankOffset = data.find(BLANK_DIFF, firstDiffLoc)
quickMaster = data.find(QUICK_MASTER, firstDiffLoc)
if quickMaster == -1:
    quickMaster = data.find(QUICK_MASTER_RERATE, firstDiffLoc)

secondOffset = quickMaster if quickMaster < firstBlankOffset else firstBlankOffset

#Now we need to check the difference in offset between
#the first and second difficulty sets.
#I can't find a DLL right now that actually has MID 1 and I don't care enough.
SONGSIZE = int(secondOffset-firstDiffLoc)
if SONGSIZE > 300:
    SONGSIZE = SONGSIZE // 2

#Lastly we need to find the STRING_TABLE_OFFSET.
STRING_TABLE_OFFSET = 0x10000000
POINTER_TABLE_OFFSET = 0
foundOffsets = False

#So we still don't know the correct STRING_TABLE_OFFSET or difficulty offsets.
#How will we figure it out?
#The only way I know how.
#.✫B*RﾟU･TﾟE｡.F☆O.R*C｡E･ﾟ✫*.
while not foundOffsets:
    #We're looking for the first artist. 
    #SUGI & REO
    STRING_TABLE_OFFSET += 1
    for x in range(50):
        testOffset = struct.unpack("<L", data[(OFFSET-x)-4:(OFFSET-x)])[0]-STRING_TABLE_OFFSET
        try:
            testString = struct.unpack("10s", data[testOffset:testOffset+10])[0].decode("shift_jisx0213").split('\0', 1)[0]
            if testString == "SUGI & REO":
                POINTER_TABLE_OFFSET = x
                foundOffsets = True
                break
        except:
            pass
    
# print(POINTER_TABLE_OFFSET)
# print(OFFSET)
# print(STRING_TABLE_OFFSET)

def getByteFormat(data, loc):
    return bytearray(data[loc:loc+128]).index(0)
    
def retrieveString(data, x, offset):
    stringLoc = struct.unpack("<L", data[offset-x-4:offset-x])[0]-STRING_TABLE_OFFSET
    # print("stringLoc: " + str(struct.unpack("<L", data[offset-x-4:offset-x])[0]-STRING_TABLE_OFFSET))
    stringLength = getByteFormat(data, stringLoc)
    return struct.unpack(str(stringLength)+"s", data[stringLoc:stringLoc+stringLength])[0].decode("shift_jisx0213").split('\0', 1)[0]

# FILENAME_OFFSET_LIST = 0x2B1344
FILENAME_OFFSET_LIST = 0x2B438C

#NOW THERE'S STILL MORE FUCK
#We need to find the filename offset list.
#AND THEN we have to find the goddamn filename list offset.
#IT NEVER ENDS
FILENAME_OFFSET_LIST_BYTES = b"\x00\x00\x00\x00\xEC\xFF\xFF\xFF"
FILENAME_OFFSET_LIST = data.find(FILENAME_OFFSET_LIST_BYTES)-4

def getIFSInfo(ifsFilePath):
    ifsFile = IFS(ifsFilePath)
    ifsTreeFiles = ifsFile.tree.all_files

    sndFile = ifsFilePath[:-4]+"_2nd.ifs"
    if (os.path.exists(sndFile)):
        sndIfs = IFS(sndFile)
        for file in sndIfs.tree.all_files:
            ifsTreeFiles.append(file)

    notecounts = []
    bpm = {}
    
    for i, diff in enumerate(DIFFICULTY_TYPES):
        bpmLow = -1
        bpmHigh = -1
        notecount = 0
        filename = ""

        diffName = diff if "bp" not in diff else diff[:-2]

        for embeddedFile in ifsTreeFiles:
            if embeddedFile.name[-6:][:2] == diff and ".bin" in embeddedFile.name:
                chartFile = embeddedFile.load()
                # if chartFile:
                chart = Chart(chartFile)
                filename = embeddedFile.name

                notecount = chart.notecount
                
                bpmLow = chart.bpmLow
                bpmHigh = chart.bpmHigh
 
        notecounts.append(notecount)
        bpm[i] = {
            "bpmLow": bpmLow,
            "bpmHigh": bpmHigh,
            "filename": filename
        }

    return (notecounts, bpm)

def getTrackid(slot, offset, filenameOffsetMinus):
    # This is all a bit messy, but if it works... sorry.
    internal_id = bytearray(data[offset+slot:offset+slot+2])
    internal_id = int.from_bytes(internal_id, byteorder='little')
    filename_id_bullshit = FILENAME_OFFSET_LIST + (32 * internal_id)
    filename_offset = data[filename_id_bullshit:filename_id_bullshit+3]
    filename_offset = int.from_bytes(filename_offset, byteorder='little')
    if filenameOffsetMinus == 0:
        #Lazy, so lazy.
        for x in range(10000):
            if data[filename_offset-x:filename_offset-x+4] == b'\x70\x6F\x70\x73':
                filenameOffsetMinus = x
                break
    filename_offset = filename_offset - filenameOffsetMinus
    
    return internal_id, filename_offset, offset, filenameOffsetMinus

with open(filename, 'w', encoding="utf8") as file:
    chartid = 0
    songCount = 0

    songDB = {}
    names = set()

    offset = OFFSET
    filenameOffsetMinus = 0

    while True:
        difficulties = [0 if x == 1 else x for x in bytearray(data[offset:offset+6])]

        trackids = []
        filename_offsets = []
        filenames = []
        slots = [6, 8, 10, 12, 14, 16]
        for slot in slots:
            internal_id, filename_offset, offset, filenameOffsetMinus = getTrackid(slot, offset, filenameOffsetMinus)
            trackids.append(internal_id)
            filename_offsets.append(filename_offset)

        if (sum(difficulties[:3]) > 5):
            genre = fixName(retrieveString(data, POINTER_TABLE_OFFSET+8, offset))
            song = fixName(retrieveString(data, POINTER_TABLE_OFFSET+4, offset))
            artist = fixName(retrieveString(data, POINTER_TABLE_OFFSET, offset))

            print(song)

            lockedBytes = int.from_bytes(data[offset-16:offset-12], byteorder="little")
            locked = (lockedBytes & 0x08000000) != 0 or (lockedBytes & 0x00000080) != 0 or (lockedBytes & 0x08000080) != 0

            # 2**30 appears to be licenses which need to be server unlocked via event/phase.

            # jacket_name = retrieveString(data, POINTER_TABLE_OFFSET-44, offset)
            version = data[offset-12]

            # for filename_offset in filename_offsets:
            #     try: 
            #         filenames.append(bytearray(data[filename_offset:filename_offset+32]).decode("ascii").split('\0', 1)[0])
            #     except:
            #         try:
            #             filenames.append(bytearray(data[filename_offset:filename_offset+26]).decode("shift-jis").split('\0', 1)[0])
            #         except:
            #             filenames.append("NULL")

            try: 
                filename = bytearray(data[filename_offsets[0]:filename_offsets[0]+32]).decode("ascii").split('\0', 1)[0]
            except Exception as e:
                try:
                    filename = bytearray(data[filename_offsets[0]:filename_offsets[0]+26]).decode("shift-jis").split('\0', 1)[0]
                except:
                    filename = "NULL"

            if song in ["０１２３４５６７８９", "ナニヌネノ", "ランダム Lv 4", "cs_kraf_1a", "ランダム Lv 44", "ランダム Lv 36"]:
                #This tells us we've run out of songs.
                #There's probably a nicer way to look for this.
                print("Found " + str(songCount) + " songs.")
                file.write(json.dumps(songDB))
                break

            notecount = {}
            bpm = {}

            try:
                (notecount, bpm) = getIFSInfo(songFiles[filename])
                for i, cnt in enumerate(notecount):
                    if difficulties[i] == 0 and cnt != 0:
                        difficulties[i] = 1
            except KeyError as e:
                print("Couldn't find file for filename: {}".format(filename))

            if len(song) > 0 and len(genre) > 0 and len(artist) > 0 and len(song+genre+artist) > 5:
                if song in names:
                    song += " UPPER"
                
                names.add(song)
                songDB[chartid] = {"music_num": chartid, "title": song, "artist": artist, "genre": genre, "version": version, "locked": locked, "difficulties": difficulties, "filename": filename, "notecount": notecount, "bpm": bpm}
                #songDB[chartid] = {"music_num": chartid, "title": song, "artist": artist, "genre": genre, "version": version, "difficulties": difficulties, "filenames": filenames, "trackids": trackids, "locked": locked}
                
                # if len(jacket_name) > 0:
                #     songDB[chartid]["jacket_name"] = jacket_name

                songCount += 1

        chartid += 1
        offset = offset+SONGSIZE
