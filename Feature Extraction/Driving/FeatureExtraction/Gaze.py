from typing import Tuple, List, Optional
import numpy

from .. import driveUtilities
from ..NavigationDemoLogParser import NavigationDemoLogParser, DrivingDemoLogParserBase
from . import Position
from .PathIntegration import HardBinDistances

def MakeGazeGridFeatures(eyetrace: numpy.ndarray, nTRs: int, screenSize: Tuple[int, int] = (1024, 768),
						 gridSpacings: [List[int], numpy.ndarray] = numpy.geomspace(16, 512, 6), eyetrackingFPS: int = 60,
						 TRDuration: float = 2.0045, names: bool = False):
	"""
	Makes gaze grid features
	@param eyetrace: 		raw framewise gaze positions in screen space
	@param nTRs: 			number of TRs
	@param screenSize: 		size of the screen in pixels
	@param gridSpacings: 	size of grid spacing in pixels
	@param eyetrackingFPS: 	eyetracking frame rate
	@param TRDuration: 		TR length
	@param names:			return names of features instead of the values?
	@return: downsampled eyetracking gaze grid features
	"""
	if names:
		gridNames = Position.GetGridPyramidNames(gridSpacings, distanceTile = 4)
		return ['Gaze ' + n for n in gridNames]

	rawGridResponses = Position.GetGridPyramidResponses(eyetrace,
														gridSpacings)
	downsampled = numpy.zeros([nTRs, rawGridResponses.shape[1]])
	for i in range(nTRs):
		start = (int)(i * TRDuration * eyetrackingFPS)
		end = start + (int)(TRDuration * eyetrackingFPS)
		downsampled[i, :] = numpy.mean(rawGridResponses[start:end, :], 0)

	return downsampled


def PixelToDegreesFromCenter(px: int, FOV: int = 110, screenWidth: int = 1024):
	"""
	Converts a pixel index to degrees from the center of the frame.
	@param px: 			pixel index
	@param FOV: 		FOV of screen
	@param screenWidth:	Screen width in pixels
	@return:
	"""
	px -= (screenWidth / 2)
	radius = screenWidth / 2 / numpy.tan(numpy.deg2rad(FOV / 2))
	return numpy.rad2deg(numpy.arctan(px / radius))


def MakeGazeDirectionBinnedFeatures(parser: NavigationDemoLogParser, eyetrace: numpy.ndarray, nTRs: Optional[int] = None,
									screenSize: Tuple[int, int] = (1024, 768), FOV: int = 110, eyetrackingFPS: int = 60,
									binCenters: Tuple[int] = (0, 45, 90, 135, 180, 225, 270, 315),
									TRDuration: float = 2.0045, names: bool = False):
	if names:
		return ['Gaze direction binned {} degrees'.format(b) for b in binCenters]

	if nTRs is None:
		nTRs = parser.nTRs

	nBins = len(binCenters)
	centers = list(binCenters) + [360]
	centers = numpy.array(centers)

	rotations = parser.RawPlayerRotations(nTRs)
	gazeDirectionFrameReference = PixelToDegreesFromCenter(eyetrace[:, 0].copy(), FOV, screenSize[0])[:int(nTRs * TRDuration * eyetrackingFPS)]
	for i in range(gazeDirectionFrameReference.shape[0]):
		index = int(i / (eyetrackingFPS / parser.FPS))
		if index >= rotations.shape[0]:
			index = rotations.shape[0] - 1
		gazeDirectionFrameReference[i] += rotations[index, 2]

	features = numpy.zeros([int(nTRs * TRDuration * eyetrackingFPS), nBins])
	if gazeDirectionFrameReference.shape[0] < features.shape[0]:
		print('Warning: less eyetracking data than brain data; there will be zeros at the end')
	for i in range(gazeDirectionFrameReference.shape[0]):
		angle = numpy.mod(gazeDirectionFrameReference[i], 360)
		diffs = numpy.abs(angle - centers)
		index = numpy.argmin(diffs) % nBins
		features[i, index] = 1

	out = numpy.zeros([nTRs, features.shape[1]])
	for TR in range(nTRs):
		start = int(TR * TRDuration * eyetrackingFPS)
		end = start + int(TRDuration * eyetrackingFPS)
		out[TR, :] = numpy.mean(features[start:end, :], 0)

	return out


def MakeGazeDirectionFeatures(parser: NavigationDemoLogParser, eyetrace: numpy.ndarray, nTRs: Optional[int] = None,
							  screenSize: Tuple[int, int] = (1024, 768), FOV: int = 110, eyetrackingFPS: int = 60,
							  TRDuration: float = 2.0045, names: bool = False):
	"""
	Makes 6-fold compressed allocentric gaze direction features. Head direction is the heading of the car.
	Gaze direction is the world direction that the subject is looking
	@param parser: 			log parser
	@param eyetrace: 		raw framewise gaze position in stimulus video space
	@param nTRs: 			number of TRs, will default to what's in the parser
	@param screenSize: 		size of screen in pixels
	@param FOV: 			FOV of in-world camera
	@param eyetrackingFPS: 	eyetracking rate
	@param TRDuration: 		length of TR in seconds
	@param names:			return names of features instead of the values?
	@return:
	"""

	if names:
		return ['Gaze direction 6-fold phase 0', 'Gaze direction 6-fold phase 90']

	if nTRs is None:
		nTRs = parser.nTRs

	rotations = parser.RawPlayerRotations(nTRs)
	gazeDirectionFrameReference = PixelToDegreesFromCenter(eyetrace[:, 0].copy(), FOV, screenSize[0])[:int(nTRs * TRDuration * eyetrackingFPS)]
	for i in range(gazeDirectionFrameReference.shape[0]):
		index = int(i / (eyetrackingFPS / parser.FPS))
		if index >= rotations.shape[0]:
			index = rotations.shape[0] - 1
		gazeDirectionFrameReference[i] += rotations[index, 2]
	gazeDirectionFrameReference += 180

	features = numpy.zeros([int(nTRs * TRDuration * eyetrackingFPS), 2])
	gazeAngle = gazeDirectionFrameReference * 6 * numpy.pi / 180.0

	if gazeAngle.shape[0] < features.shape[0]:
		print('Warning: less eyetracking data than brain data; there will be zeros at the end')

	features[:gazeAngle.shape[0], 0] = numpy.sin(gazeAngle)
	features[:gazeAngle.shape[0], 1] = numpy.cos(gazeAngle)

	downsampled = numpy.zeros([nTRs, 2])
	for i in range(nTRs):
		start = int(i * TRDuration * eyetrackingFPS)
		end = start + int(TRDuration * eyetrackingFPS)
		downsampled[i, :] = features[start:end, :].mean(0)

	return downsampled


# Saccade and fixation detection
# mostly adapted from https://github.com/esdalmaijer/PyGazeAnalyser/blob/master/pygazeanalyser/detectors.py

def RemoveMissingEyetrackingData(x, y, time, missing):
	"""
	Removes timepoints in which data is missing
	@param x: 		x position of eye traces
	@param y: 		y position of eye traces
	@param time: 	timestamps of each entry in x and y
	@param missing: value that indicates things are missing
	@return:
	"""
	mx = numpy.array(x == missing, dtype = int)
	my = numpy.array(y == missing, dtype = int)
	notMissing = (mx + my) != 2
	xFiltered = x[notMissing]
	yFiltered = y[notMissing]
	timeFiltered = time[notMissing]
	return xFiltered, yFiltered, timeFiltered


def RemoveNaNs(x, y, time):
	"""
	The equality doesn't work with NaN
	@param x:
	@param y:
	@param time:
	@return:
	"""
	isGood = numpy.logical_and(numpy.isfinite(x), numpy.isfinite(y))
	return x[isGood], y[isGood], time[isGood]


class EyetrackingEvent():
	"""
	Base class for fixations and saccades
	"""
	startTime: float = 0
	endTime: float = 0
	X: int = 0
	y: int = 0

	def __init__(self, startTime, endTime, X, Y):
		self.startTime = startTime
		self.endTime = endTime
		self.X  = X
		self.Y = Y

	def __str__(self):
		return "X: {:.2f}, Y: {:.2f}, start time: {}, end time: {}".format(self.X, self.Y, self.startTime, self.endTime)

class Fixation(EyetrackingEvent):
	"""
	Class for fixation
	"""
	def __init__(self, startTime, endTime, X, Y):
		super(Fixation, self).__init__(startTime, endTime, X, Y)

	def __str__(self):
		return "Fixation " + super(Fixation, self).__str__()

class Saccade(EyetrackingEvent):
	"""
	Class for saccades
	"""
	endX: int = 0
	endY: int = 0

	def __init__(self, startTime, endTime, startX, startY, endX, endY):
		super(Saccade, self).__init__(startTime, endTime, startX, startY)
		self.endX = endX
		self.endY = endY

	@property
	def startX(self):
		return self.X

	@property
	def startY(self):
		return self.Y

	@property
	def deltaX(self):
		return self.endX - self.startX

	@property
	def deltaY(self):
		return self.endY - self.startY

	@property
	def Orientation(self):
		"""
		Orientation of the saccade in degrees in the standard polar reference frame where
		+X is the 0, and angles increase CCW
		@return:
		"""
		return numpy.arctan2(self.deltaY, self.deltaX) * 180 / numpy.pi

	@property
	def Magnitude(self):
		"""
		Magnitude of the saccade
		@return:
		"""
		return numpy.sqrt(self.deltaX ** 2 + self.deltaY ** 2)

	def __str__(self):
		return "Saccade start position [{:.2f} {:.2f}], end position [{:.2f} {:.2f}]]\n" \
			   "Magnitude {:.2f} Orientation {:.2f}\n" \
			   "start time: {}, end time: {}".format(self.X, self.Y, self.endX, self.endY, self.Magnitude, self.Orientation, self.startTime, self.endTime)


def DetectFixations(x, y, time, missing = numpy.nan, maxDistance = 25, minDuration = 50, indices = False):
	"""
	Detect fixation periods in the data
	@param x:			x eye trace
	@param y:			y eye trace
	@param time:		time
	@param missing:		value for missing data
	@param maxDistance:	max inter-sample distance in pixels for fixation
	@param minDuration:	minimum duration of fixation, same units as time
	@param indices:		store indices into the time parameter instead of the actual time?
	@return: list of Fixation objects
	"""

	if (numpy.isnan(missing)):
		x, y, time = RemoveNaNs(x, y, time)
	else:
		x, y, time = RemoveMissingEyetrackingData(x, y, time, missing)

	fixations = []

	distances = numpy.sqrt(numpy.diff(x) ** 2 + numpy.diff(y) ** 2)

	isFixating = False
	startIndex = -1
	endIndex = -1
	for i in range(x.shape[0] - 1):
		# calculate Euclidean distance from the current fixation coordinate
		# to the next coordinate

		dist = distances[i]
		# check if the next location is below distance threshold
		if dist <= maxDistance and not isFixating:
			# start a new fixation
			isFixating = True
			startIndex = i
		elif dist > maxDistance and isFixating:
			# end the current fixation
			isFixating = False
			# store fixation if the duration is above the threshold
			endIndex = i
			if (time[endIndex] - time[startIndex]) >= minDuration:
				fixations.append(Fixation(time[startIndex] if not indices else startIndex,
										  time[endIndex] if not indices else endIndex,
										  numpy.mean(x[startIndex:endIndex]), numpy.mean(y[startIndex:endIndex])))

	# add last fixation end (we can lose it if dist > maxDistance is false for the last point)
	if isFixating:
		endIndex = x.shape[0] - 1
		fixations.append(Fixation(time[startIndex] if not indices else startIndex,
								  time[endIndex] if not indices else endIndex,
								  numpy.mean(x[startIndex:endIndex]), numpy.mean(y[startIndex:endIndex])))

	return fixations


def DetectSaccadesFromFixation(x, y, time, missing = numpy.nan, maxDistance = 25, minDuration = 50, indices = False,
							   magnitudeThreshold: Optional[int] = 1280):
	"""
	Uses the inverse of the fixations to get saccades, because the saccade detection
	can have many false positives and is harder to tweak, and the fixations can take care of smooth pursuit
	@param x:			x eye trace
	@param y:			y eye trace
	@param time:		time
	@param missing:		value for missing data
	@param maxDistance:	max inter-sample distance in pixels for fixation
	@param minDuration:	minimum duration of fixation, same units as time
	@param indices:		store indices into the time parameter instead of the actual time?
	@param magnitudeThreshold:	saccades bigger than this are dropped because they are probably noise
	@return:
	"""
	if (numpy.isnan(missing)):
		x, y, time = RemoveNaNs(x, y, time)
	else:
		x, y, time = RemoveMissingEyetrackingData(x, y, time, missing)

	fixations = DetectFixations(x, y, time, missing, maxDistance, minDuration, True)
	saccades = []
	if (fixations[0].startTime > 0):
		saccades.append(Saccade(time[0] if not indices else 0,
								time[fixations[0].startTime] if not indices else fixations[0].startTime,
								x[0], y[0], fixations[0].X, fixations[0].Y))
	for i in range(0, len(fixations) - 1):
		first = fixations[i]
		second = fixations[i + 1]
		saccades.append(Saccade(first.endTime if indices else time[first.endTime],
								second.startTime if indices else time[second.startTime],
								x[first.endTime], y[first.endTime], x[second.startTime], y[second.startTime]))
	if (fixations[-1].endTime < (time.shape[0] - 1)):
		saccades.append(Saccade(time[fixations[-1].endTime] if not indices else fixations[-1].endTime,
								time.shape[0] - 1 if indices else time[-1],
								x[fixations[-1].endTime], y[fixations[-1].endTime], x[-1], y[-1]))
	if magnitudeThreshold is None:
		return saccades
	else:
		out = []
		for s in saccades:
			if s.Magnitude <= magnitudeThreshold:
				out.append(s)
		return out


def DetectSaccades(x, y, time, missing = numpy.nan, minDuration = 5, velocityThreshold = 40, accThreshold = 340,
				   magnitudeThreshold: Optional[int] = 1280):
	"""
	Detect saccades in data. Note time should be in milliseconds because of velocity calculations.
	Saccade starts are detected as velocity > thresh OR acc > thresh
	@param x:						x eye trace
	@param y:						y eye trace
	@param time:					time in milliseconds
	@param missing:					value for missing data
	@param minDuration: 			minimum saccade duration in milliseconds
	@param velocityThreshold:		minimum saccade velocity in px/sec
	@param accThreshold:			minimum saccade acceleration in px/sec
	@param magnitudeThreshold:	saccades bigger than this are dropped because they are probably noise
	@return: list of Saccade objects
	"""
	if (numpy.isnan(missing)):
		x, y, time = RemoveNaNs(x, y, time)
	else:
		x, y, time = RemoveMissingEyetrackingData(x, y, time, missing)

	saccades = []

	# INTER-SAMPLE MEASURES
	# the distance between samples is the square root of the sum
	# of the squared horizontal and vertical interdistances
	distances = (numpy.diff(x) ** 2 + numpy.diff(y) ** 2) ** 0.5
	# get inter-sample times in seconds
	deltaTime = numpy.diff(time) / 1000

	# VELOCITY AND ACCELERATION
	# the velocity between samples is the inter-sample distance
	# divided by the inter-sample time
	velocity = distances / deltaTime
	# the acceleration is the sample-to-sample difference in
	# eye movement velocity
	acceleration = numpy.abs(numpy.diff(velocity))

	# SACCADE START AND END
	searchStartIndex = 0
	stop = False

	startIndex = -1
	endIndex = -1
	while not stop:
		# this seems real un-optimized

		# detect saccade starts
		starts = numpy.where(numpy.logical_or(velocity[1 + searchStartIndex:] > velocityThreshold, acceleration[searchStartIndex:] > accThreshold))[0]
		if len(starts) > 0:
			# timestamp for starting position
			startIndex = searchStartIndex + starts[0] + 1
			if startIndex >= len(time) - 1:
				startIndex = len(time) - 2

			# detect saccade endings
			ends = numpy.where(numpy.logical_and(velocity[1 + startIndex:] < velocityThreshold, acceleration[startIndex:] < accThreshold))[0]
			if len(ends) > 0:
				# timestamp for ending position
				endIndex = ends[0] + 1 + startIndex + 2
				if endIndex >= len(time):
					endIndex = len(time) - 1

				# ignore saccades that did not last long enough
				if (time[endIndex] - time[startIndex]) >= minDuration:
					saccades.append(Saccade(time[startIndex], time[endIndex], x[startIndex], y[startIndex], x[endIndex], y[endIndex]))

				# update t0i
				searchStartIndex = 0 + endIndex
			else:
				stop = True
		else:
			stop = True

	if magnitudeThreshold is None:
		return saccades
	else:
		out = []
		for s in saccades:
			if s.Magnitude <= magnitudeThreshold:
				out.append(s)
		return out


def SaccadesToMatrix(saccades: List[Saccade]):
	"""
	Converts a list of saccade objects to a matrix
	@param saccades:
	@param totalSamples:
	@return:
	"""
	saccadeVects = numpy.zeros([len(saccades), 2])
	# we just assume instantaneous saccades and only use the start time
	# convert the list of saccades back to timeseries
	for i, saccade in enumerate(saccades):
		saccadeVects[i, :] = (saccade.Orientation, saccade.Magnitude)
	return saccadeVects

def BinnedSaccadeToTimeseries(binned: numpy.ndarray, saccades: List[Saccade], totalSamples: int):
	"""
	Converts a binned set of saccades to timeseries. We jump through this because if we directly
	convert to timeseries first, the 0 entries get binned also and we don't want that
	@param binned:
	@param saccades:
	@param totalSamples:
	@return:
	"""
	out = numpy.zeros([totalSamples, binned.shape[1]])
	for i, saccade in enumerate(saccades):
		out[saccade.startTime, :] = binned[i, :]
	return out



def BinSaccadeOrientations(saccades: List[Saccade], totalSamples: int, nAngleBins: int = 8):
	"""
	Bin saccades solely by direction
	@param saccades:
	@param totalSamples:
	@param nAngleBins:
	@return:
	"""
	saccadeVects = SaccadesToMatrix(saccades)
	binned = driveUtilities.HardBinAngles(saccadeVects[:, 0], nAngleBins)
	return BinnedSaccadeToTimeseries(binned, saccades, totalSamples)


def BinSaccadeMagnitudes(saccades: List[Saccade], totalSamples: int, distanceBinEdges = (50, 100, 150, 250)):
	"""
	Bin saccades solely by magnitude
	@param saccades:
	@param totalSamples:
	@param distanceBinEdges:
	@return:
	"""
	saccadeVects = SaccadesToMatrix(saccades)
	binned =  HardBinDistances(saccadeVects[:, 1], numpy.array(distanceBinEdges))
	return BinnedSaccadeToTimeseries(binned, saccades, totalSamples)


def BinSaccades2D(saccades: List[Saccade], totalSamples: int, distanceBinEdges = (50, 100, 150, 250), nAngleBins: int = 8):
	"""
	Bins saccades in 2D polar space
	@param saccades:			list of parsed saccades, note the time field should be in samples rather than time
	@param totalSamples:
	@param distanceBinEdges:
	@param nAngleBins:
	@return:
	"""
	saccadeVects = SaccadesToMatrix(saccades)

	angleResponses = driveUtilities.HardBinAngles(saccadeVects[:, 0], nAngleBins)
	distanceResponses = HardBinDistances(saccadeVects[:, 1], numpy.array(distanceBinEdges))

	nFeatures = angleResponses.shape[1] * distanceResponses.shape[1]
	features = numpy.zeros([angleResponses.shape[0], nFeatures])

	# keep distances per angle contiguous
	for angle in range(nAngleBins):
		for distance in range(distanceResponses.shape[1]):
			features[:, distanceResponses.shape[1] * angle + distance] = numpy.multiply(angleResponses[:, angle], distanceResponses[:, distance])

	return BinnedSaccadeToTimeseries(features, saccades, totalSamples)

def ReshapeWeights(weights: numpy.ndarray, nAngleBins: int = 8, nDistanceBins: int = 5):
	"""
	Thakes the flat 2D weights array and reshapeds into a 3D array where the 2nd and 3rd dims are for the angle and distance bins
	@param weights:
	@param nAngleBins:
	@param nDistanceBins:
	@return:
	"""
	if (nAngleBins * nDistanceBins != weights.shape[0]):
		raise ValueError('Dimension mismatch')

	out = numpy.zeros([nAngleBins, nDistanceBins, weights.shape[1]])
	for angle in range(nAngleBins):
		for distance in range(nDistanceBins):
			out[angle, distance, :] = weights[nDistanceBins * angle + distance, :]
	return out