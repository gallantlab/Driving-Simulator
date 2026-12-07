from glob import glob
from typing import List
import re

from os.path import join as JoinPaths

from .. import TrackRunningDemoLogParser, FrameParsers, driveUtilities


def ParsePlayerFrameFeatures(sourceFolder : str, cameraName : str = 'PlayerView'):
	"""
	Parses frame-wise
	@param sourceFolder:	str, top level folder
	@param cameraName:		str, name of camera to use
	@return:
	"""

	logFiles : List[str] = glob(JoinPaths(sourceFolder, '*.xml'))
	if (len(logFiles) < 1):
		print('No logs found')
		return

	logFiles.sort()
	runs = []
	for log in logFiles:
		result = re.match("[0-9]{4}(-[0-9]{2}){5}", log)
		if result is not None:
			name = result.group()
			if not (name in runs):
				print(name)
				runs.append(name)
	runs.sort()