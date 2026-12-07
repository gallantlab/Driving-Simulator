from typing import List, Optional, Callable, Union
from enum import IntEnum
import numpy
import re
from scipy import signal
from .. import Geometry, driveUtilities
from ..NavigationDemoLogParser import NavigationDemoLogParser, DrivingDemoLogParserBase

def GetSoftBinDistanceNames(binCenters: numpy.ndarray) -> List[str]:
	"""
	Gets the names for features for soft-binned distances
	@param binCenters:
	@return:
	"""
	return ['Distance {}'.format(int(i)) for i in binCenters]


def SoftBinDistances(distance: numpy.ndarray, binCenters: numpy.ndarray, binStdevs: Union[numpy.ndarray, float]) -> numpy.ndarray:
	"""
	Soft-bins distances. Whatever calling thing should figure out log transforms, etc
	@param distance:	[TR] array list of distances
	@param binCenters:	bin distance centers
	@param binStdevs: 	list of bin sizes (standard deviations), or a single value to apply to all bins
	@return: [TR x bins] binned responses
	"""
	features = numpy.zeros([distance.shape[0], len(binCenters)])
	if (type(binStdevs) == float) or (type(binStdevs) == int):
		binStdevs = numpy.ones(len(binCenters)) * binStdevs
	for bin in range(len(binCenters)):
		features[:, bin] = numpy.exp(-1 * (distance - binCenters[bin]) ** 2 / (2 * binStdevs[bin] ** 2))
	features[features < 1e-4] = 0
	return features


def GetHardBinDistanceNames(binEdges: numpy.ndarray) -> List[str]:
	"""
	Get names for features for hard binned distances
	@param binEdges:
	@return:
	"""
	out = []
	for i in range(binEdges.shape[0] - 1):
		out.append('Distance {} to {}'.format(int(binEdges[i]), int(binEdges[i + 1])))
	return out


def HardBinDistances(distance: numpy.ndarray, binEdges: numpy.ndarray) -> numpy.ndarray:
	"""
	Hard bins distances. Whatever calling functions should figure out transforms, etc
	Are indicator variables.
	@param distance: 	[TR] array list of distances
	@param binEdges: 	bin edges. the first and last bins will extend into infinity
	@return: 	[TR x bins] binned responses
	"""
	features = numpy.zeros([distance.shape[0], binEdges.shape[0] + 1])
	for i in range(len(binEdges) + 1):
		low = 0 if (i == 0) else binEdges[i - 1]
		high = numpy.inf if (i == len(binEdges)) else binEdges[i]
		values = numpy.logical_and(distance >= low, distance < high)
		features[values, i] = 1
	return features


def GetPathDistanceElapsed(parser: NavigationDemoLogParser, nTRs: Optional[int] = None):
	"""
	Gets nav segment distance elapsed at each TR
	@param parser: 			navigation parser objects
	@param nTRs: 			number of TRs, if None will let the parser decide
	@return: [TR] array of segment distance elapsed
	"""
	positions = parser.GetPlayerPositions(nTRs)
	if nTRs is None:
		nTRs = positions.shape[0]
	segments = parser.GetIsSegment(nTRs)

	distanceElapsed = numpy.zeros(nTRs)
	for TR in range(1, nTRs):
		if segments[TR] > 0:
			distanceElapsed[TR] = distanceElapsed[TR - 1] + numpy.linalg.norm(positions[TR, :2] - positions[TR - 1, :2])

	return distanceElapsed


def GetPathDistance(parser: NavigationDemoLogParser, nTRs: Optional[int] = None) -> numpy.ndarray:
	"""
	Gets the length of each segment. Basically, for each TR in a segment, they will have the same value
	@param parser: 	navigation parser object
	@param nTRs: 	number of TRs, if None will let the parser decide
	@return:  [TR] array of the path distance at each TR, 0 if not in a segment.
	"""
	distanceElapsed = GetPathDistanceElapsed(parser, nTRs)
	nTRs = len(distanceElapsed)
	if distanceElapsed[-1] > 0:	# ending during a segment, so we approximate total path distance using fraction beeline remaining
		distanceElapsed[-1] /= parser.GetFractionBeelineDistanceRemainingAtEnd(nTRs)
	for i in range(nTRs - 2, -1, -1):
		if (distanceElapsed[i] > 0) and (distanceElapsed[i] < distanceElapsed[i + 1]):
			distanceElapsed[i] = distanceElapsed[i + 1]
	return distanceElapsed


def MakePathDistanceElapsedFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, logDistance: bool = True,
							    	binCenters: numpy.ndarray = numpy.arange(1, 13), binStdevs: Union[numpy.ndarray, float] = 0.25,
									softBins: bool = True, names: bool = False) -> numpy.ndarray:
	"""
	Get a binned representation of path distance elapsed
	Represents a scalar value
	@param parser: 			navigation parser objects
	@param nTRs: 			number of TRs, if None will let the parser decide
	@param logDistance: 	use ln(distance) in bins?
	@param binCenters: 		list of bin centers if soft bins, list of bin edges if hard bins
	@param binStdevs: 		list of bin sizes (standard deviations), or a single value to apply to all bins
	@param softBins:		soft bin the features?
	@param names:			return names of features instead of the values?
	@return: [TR x bin] responses
	"""
	if names:
		distanceNames = GetSoftBinDistanceNames(binCenters) if softBins else GetHardBinDistanceNames(binCenters)
		out = []
		for distance in distanceNames:
			out.append('{}Path Distance elapsed {}'.format('Log ' if logDistance else '', distance))
		return out


	distanceElapsed = GetPathDistanceElapsed(parser, nTRs)
	segments = parser.GetIsSegment(nTRs)
	if logDistance:
		distanceElapsed = numpy.log(distanceElapsed + 1)
	features = SoftBinDistances(distanceElapsed, binCenters, binStdevs) if softBins else HardBinDistances(distanceElapsed, binCenters)
	features[segments == 0, :] = 0
	return features


def MakePathDistanceElapsedPhaseFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None,
										 periods: Union[float, numpy.ndarray, List[float]] = [2500, 5000, 10000]) -> numpy.ndarray:
	"""
	Gets a phase representation fo path distance elapsed using sinusoidal functions.
	This is like route progression, but the distance is not normalized to 1
	@param parser:		navigation parser objects
	@param nTRs: 		number of TRs, if Non will let the parser decide
	@param periods: 	periodicity of the sinusoids in unreal units, i.e. centimeters
	@return: sine/cosine paires
	"""
	distanceElapsed = GetPathDistanceElapsed(parser, nTRs)

	if ((type(periods) == float) or (type(periods) == int)):
		periods = [periods]
	if (type(periods) == list):
		periods = numpy.array(periods)

	features = numpy.zeros([distanceElapsed.shape[0], periods.shape[0] * 2])
	for i in range(periods.shape[0]):
		scalingFactor = 2 * numpy.pi / periods[i]
		features[:, i * 2] = numpy.sin(distanceElapsed * scalingFactor)
		features[:, i * 2 + 1] = numpy.cos(distanceElapsed * scalingFactor)
	features[distanceElapsed == 0, :] = 0	# zero out the bits not in a navigational segment
	return features


def MakeTimeElapsedPhaseFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, TRDuration: float = 2.0045,
								 periods: Union[float, numpy.ndarray, List[float]] = [15, 30, 60, 90, 120],
								 names: bool = False) -> Union[numpy.ndarray, List[str]]:
	"""
	Phase representation of time elapsed since beginning of each segment using pairs of sinusoids
	@param parser:		navigation parser objects
	@param nTRs: 		number of TRs, if Non will let the parser decide
	@param TRDuration:	length in seconds of each TR
	@param periods: 	periodicity of the sinusoids in seconds
	@param names:				return names of features instead of the values?
	@return:
	"""

	if ((type(periods) == float) or (type(periods) == int)):
		periods = [periods]
	if (type(periods) == list):
		periods = numpy.array(periods)

	if names:
		out = []
		for i in range(periods.shape[0]):
			out.append('Time Elapsed Period {} Phase 0'.format(periods[i]))
			out.append('Time Elapsed Period {} Phase 90'.format(periods[i]))
		return out

	segments = parser.GetIsSegment(nTRs)

	timeElapsed = numpy.zeros_like(segments, dtype = float)
	for i in range(1, timeElapsed.shape[0]):
		if (segments[i]):
			timeElapsed[i] = timeElapsed[i - 1] + 1
	timeElapsed *= TRDuration
	features = numpy.zeros([segments.shape[0], periods.shape[0] * 2])
	for i in range(periods.shape[0]):
		scalingFactor = 2 * numpy.pi / periods[i]
		features[:, i * 2] = numpy.sin(timeElapsed * scalingFactor)
		features[:, i * 2 + 1] = numpy.cos(timeElapsed * scalingFactor)
	features[segments == 0, :] = 0
	return features


def MakeTimeElapsedFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, TRDuration: float = 2.0045,
							binCenters: numpy.ndarray = numpy.arange(10, 501, 10), binStdevs: Union[numpy.ndarray, float] = 3.0,
							softBins = True, names: bool = False) -> Union[numpy.ndarray, List[str]]:
	"""
	Makes binned time elapsed features
	@param parser: 			navigation parser objects
	@param nTRs: 			number of TRs, if None will let the parser decide
	@param TRDuration:		length of TR in seconds
	@param binCenters: 		centers of bin in seconds elapsed if soft bins, edges if hard bins
	@param binStdevs: 		stdev of soft bins in seconds
	@param softBins: 		soft or hard bins?
	@param names:				return names of features instead of the values?
	@return:
	"""
	if names:
		timeNames = GetSoftBinDistanceNames(binCenters) if softBins else GetHardBinDistanceNames(binCenters)
		out = []
		for time in timeNames:
			out.append('Time Elapsed {}'.format(time.replace('Distance', 'Time')))
		return out

	segments = parser.GetIsSegment(nTRs)

	timeElapsed = numpy.zeros_like(segments, dtype = float)
	for i in range(1, timeElapsed.shape[0]):
		if (segments[i]):
			timeElapsed[i] = timeElapsed[i - 1] + 1
	timeElapsed *= TRDuration

	features = SoftBinDistances(timeElapsed, binCenters, binStdevs) if softBins else HardBinDistances(timeElapsed, binCenters)
	features[segments == 0, :] = 0
	return features


def MakePathDistanceRemainingFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, logDistance: bool = True,
							 		  binCenters: numpy.ndarray = numpy.arange(1, 13), binStdevs: Union[numpy.ndarray, float] = 0.25,
									  softBins: bool = True, names: bool = False) -> Union[numpy.ndarray, List[str]]:
	"""
	Get a binned representation of path distance remaining.
	Represents a scalar value
	@param parser: 			navigation parser objects
	@param nTRs: 			number of TRs, if None will let the parser decide
	@param logDistance: 	use ln(distance) in bins?
	@param binCenters: 		list of bin centers if soft bins, list of bin edges if hard bins
	@param binStdevs: 		list of bin sizes (standard deviations), or a single value to apply to all bins
	@param softBins:		soft bin the features? otherwise use hard bins
	@param names:			return names of features instead of the values?
	@return: [TR x bin] responses
	"""
	if names:
		distanceNames = GetSoftBinDistanceNames(binCenters) if softBins else GetHardBinDistanceNames(binCenters)
		out = []
		for distance in distanceNames:
			out.append('{}Path Distance remaining {}'.format('Log ' if logDistance else '', distance))
		return out

	distanceElapsed = GetPathDistanceElapsed(parser, nTRs)

	if nTRs is None:
		nTRs = distanceElapsed.shape[0]

	segments = parser.GetIsSegment(nTRs)

	distanceRemaining = numpy.zeros(nTRs)
	if (segments[-1] > 0):
		if (distanceElapsed[-1] > 0):	# if the subject has convered any ground
			maxDistance = distanceElapsed[-1] / parser.GetFractionBeelineDistanceRemainingAtEnd(nTRs)
		else:
			maxDistance = parser.GetBeelineDistanceRemainingAtEnd(nTRs);
	for TR in range(nTRs - 1, 0, -1):	# what a terrible syntax compared to for (int i = nTRs - 1; i >= 0; i--)
		if segments[TR] > 0:
			distanceRemaining[TR] = maxDistance - distanceElapsed[TR]
		elif segments[TR - 1] > 0:
			maxDistance = distanceElapsed[TR - 1]

	if logDistance:
		distanceRemaining = numpy.log(distanceRemaining + 1)

	features = SoftBinDistances(distanceRemaining, binCenters, binStdevs) if softBins else HardBinDistances(distanceRemaining, binCenters)
	features[segments == 0] = 0
	return features


def MakeBeelineDistanceElapsedFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, logDistance: bool = True,
							 		   binCenters: numpy.ndarray = numpy.arange(1, 13), binStdevs: Union[numpy.ndarray, float] = 0.25,
									   softBins: bool = True, names: bool = False):
	"""
	Get a binned representation of beeline distance elapsed since the start of each sequence.
	Classic path integration. Represents a scalar value.
	@param parser: 			navigation parser objects
	@param nTRs: 			number of TRs, if None will let the parser decide
	@param logDistance: 	use ln(distance) in bins?
	@param binCenters: 		list of bin centers
	@param binStdevs: 		list of bin sizes (standard deviations), or a single value to apply to all bins
	@param names:			return names of features instead of the values?
	@return: [TR x bin] responses
	"""
	if names:
		distanceNames = GetSoftBinDistanceNames(binCenters) if softBins else GetHardBinDistanceNames(binCenters)
		out = []
		for distance in distanceNames:
			out.append('{}Beeline Distance elapsed {}'.format('Log ' if logDistance else '', distance))
		return out

	positions = parser.GetPlayerPositions(nTRs)[:, :2]	# drop z
	if nTRs is None:
		nTRs = positions.shape[0]
	isSegment = parser.GetIsSegment(nTRs)

	distanceElapsed = numpy.zeros(nTRs)

	start = None
	for TR in range(1, nTRs):
		if (isSegment[TR] and (not isSegment[TR - 1])):		# beginning of a sequence
			start = positions[TR, :]
		elif ((not isSegment[TR]) and (isSegment[TR - 1])):	# end of a sequence
			start = None
		if start is None:
			continue
		distanceElapsed[TR] = numpy.linalg.norm(positions[TR, :] - start)

	if logDistance:
		distanceElapsed = numpy.log(distanceElapsed + 1)

	features = SoftBinDistances(distanceElapsed, binCenters, binStdevs) if softBins else HardBinDistances(distanceElapsed, binCenters)
	features[isSegment == 0, :] = 0
	return features


def MakeBeelineDistanceRemainingFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, logDistance: bool = True,
							 		 	 binCenters: numpy.ndarray = numpy.arange(1, 13), binStdevs: Union[numpy.ndarray, float] = 0.25,
										 names: bool = False):
	"""
	Get a binned representation of beeline distance remaining.
	Represents a scalar value
	@param parser: 			navigation parser objects
	@param nTRs: 			number of TRs, if None will let the parser decide
	@param logDistance: 	use ln(distance) in bins?
	@param binCenters: 		list of bin centers
	@param binStdevs: 		list of bin sizes (standard deviations), or a single value to apply to all bins
	@param names:			return names of features instead of the values?
	@return: [TR x bin] responses
	"""
	if names:
		out = []
		distanceNames = GetSoftBinDistanceNames(binCenters)
		for distance in distanceNames:
			out.append('{}Beeline Distance remaining {}'.format('Log ' if logDistance else '', distance))
		return out

	destinationVectors = parser.GetVectorToTarget(nTRs)
	if nTRs is None:
		nTRs = destinationVectors.shape[0]
	beelineDistances = numpy.nan_to_num(numpy.sqrt((numpy.sum(destinationVectors ** 2, 1)))) # need a nan to num because that uses nans to represent no destination
	if logDistance:
		beelineDistances = numpy.log(beelineDistances + 1)
	return SoftBinDistances(beelineDistances, binCenters, binStdevs)


def MakePathIntegrationVectorFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, logDistances: bool = True,
									  distanceCenters: numpy.ndarray = numpy.arange(1, 13), distanceStdev: Union[numpy.ndarray, float] = 0.5,
									  angleBins: int = 8, angleStdev: float = numpy.pi / 8, minAngle: float = 0, maxAngle: float = 2 * numpy.pi,
									  featureForNoTarget: bool = True, selfAnchored = True, names: bool = False):
	"""
	Gets a binned vector representation of beeline distance elapsed. By default it is an egocentric
	vevtor to the position of the beginning of the segment. If selfAnchored is false, then it is an allocentric
	vector from the beginning of the segment. 2D variances of the BeelineDistance functions
	@param parser:				navigation log parser objects
	@param nTRs:				number of TRs, if None will let parser decide
	@param logDistances:		use ln(distance) instead of raw distance?
	@param distanceCenters:		list of bin centers, note that if logDistances, these should just be exponents
	@param distanceStdev:		list of bin sizes or a single value to apply to all bins
	@param angleBins:			number of angle bins
	@param angleStdev:			stdev of angle bin widths
	@param minAngle:			start of angle bins in rads, defaults to 0
	@param maxAngle:			end of angle bins in rads, defaults to 2pi
	@param featureForNoTarget:	include a feature for no target?
	@param selfAnchored:		use current self position/view as anchor?
	@param names:				return names of features instead of the values?
	"""
	if names:
		angleNames = driveUtilities.GetBinAngleNames(angleBins, False, minAngle, maxAngle)
		distanceNames = GetSoftBinDistanceNames(distanceCenters)
		out = []
		for angle in angleNames:
			for distance in distanceNames:
				out.append('Path integration vector {} self {} {}'.format('from' if selfAnchored else 'to', angle, distance))
		if featureForNoTarget:
			out.append('No target')
		return out

	positions = parser.GetPlayerPositions(nTRs)[:, :2]		# drop z
	rotations = parser.GetPlayerRotations(nTRs)
	isSegment = parser.GetIsSegment(nTRs)

	if nTRs is None:
		nTRs = positions.shape[0]

	vectors = numpy.zeros([nTRs, 2])
	start = None
	for TR in range(nTRs):
		if (isSegment[TR] and (not isSegment[TR - 1])):		# beginning of a sequence
			start = positions[TR, :]
		elif ((not isSegment[TR]) and (isSegment[TR - 1])):	# end of a sequence
			start = None
		if start is None:
			continue

		vectorToStart = positions[TR, :] - start
		if selfAnchored:
			rotationMatrix = Geometry.rotationMatrix(Geometry.RotatorToVector(rotations[TR, 0], rotations[TR, 2])[:2], numpy.array([0, 1]))  # rotations indexed as pitch, roll, yaw
			vectors[TR, :] = numpy.dot(rotationMatrix, vectorToStart)
		else:
			vectors[TR, :] = -1 * vectorToStart

	vectorsPolar = Geometry.cart2polar(vectors)
	if logDistances:
		vectorsPolar[:, 1] = numpy.log(vectorsPolar[:, 1] + 1)

	angleResponses = driveUtilities.binAngleDataGaussian(vectorsPolar, angleBins, angleStdev, False, minAngle, maxAngle)
	distanceResponses = SoftBinDistances(vectorsPolar[:, 1], distanceCenters, distanceStdev)

	nFeatures = angleBins * len(distanceCenters)
	if featureForNoTarget: nFeatures += 1

	features = numpy.zeros([vectorsPolar.shape[0], nFeatures])

	# indexed such that all distances per angle are contiguous
	for angle in range(angleBins):
		for distance in range(len(distanceCenters)):
			features[:, len(distanceCenters) * angle + distance] = numpy.multiply(angleResponses[:, angle], distanceResponses[:, distance])
	if featureForNoTarget:
		features[:, -1] = 1 - isSegment.astype(numpy.int32)
		features[features[:, -1] == 1, :-2] = 0  # zero out features just in case

	return features


class RouteProgressionType(IntEnum):
	"""
	Enum for space and time progression type
	"""
	Space = 0
	Time = 1


def MakeSpaceRamp(positions, isSegment, parser, nTRs):
	"""
	Helper function that makes a ramp that goes from 0 to 1 as a function of distance
	travelled along a route
	@param positions:
	@param isSegment:
	@param parser:
	@return:
	"""
	# integrate position to get distance travelled and reset for every segment
	diffs = numpy.abs(numpy.insert(numpy.diff(positions, 1, 0), 0, 0, 0))  # insert to keep same number of TRs
	for i in range(1, diffs.shape[0]):
		if isSegment[i]:
			diffs[i, :] += diffs[i - 1, :]
		else:
			diffs[i, :] = 0

	distanceTravelled = numpy.sqrt(diffs[:, 0] ** 2 + diffs[:, 1] ** 2) / 100  # X-Y distances only
	rampUpSpace = distanceTravelled.copy()  # [0 - 1] indicator of fraction of path distance travelled
	isLast = True
	spaceNormalizer = 0
	for i in range(rampUpSpace.shape[0] - 1, 1, -1):
		if (spaceNormalizer == 0):
			spaceNormalizer = rampUpSpace[i]
			if isLast:
				# approximate route distance travelled with beeline distance fraction
				spaceNormalizer /= parser.GetFractionBeelineDistanceRemainingAtEnd(nTRs)
				isLast = False
		if (rampUpSpace[i] != 0):
			rampUpSpace[i] /= spaceNormalizer
		else:
			spaceNormalizer = 0
	return rampUpSpace


def MakeTimeRamp(isSegment, parser, nTRs):
	"""
	Helper function that makes a ramp that goes from 0 to 1 as a function of time
	travelled along a route
	@param isSegment:
	@param parser:
	@return:
	"""
	rampUpTime = numpy.zeros_like(isSegment, dtype = float)
	for i in range(1, rampUpTime.shape[0]):
		if (isSegment[i]):
			rampUpTime[i] = rampUpTime[i - 1] + 1
	isLast = True
	timeNormalizer = 0
	for i in range(rampUpTime.shape[0] - 1, 1, -1):
		if (timeNormalizer == 0):
			timeNormalizer = rampUpTime[i]
			if isLast:
				# approximate route distance travelled with beeline distance fraction
				timeNormalizer /= parser.GetFractionBeelineDistanceRemainingAtEnd(nTRs)
				isLast = False
		if (rampUpTime[i] != 0):
			rampUpTime[i] /= timeNormalizer
		else:
			timeNormalizer = 0
	return rampUpTime


def MakePhaseRouteFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, compressions: List[int] = [1, 2, 4, 8],
						   space: bool = True, time: bool = True, downsampling: Optional[int] = None, resampler: Callable = signal.resample,
						   useTickValues: bool = True, eyetrackingTRs: int = 40, names: bool = False) -> Union[numpy.ndarray, List[str]]:
	"""
	Makes phase-based features for route progression
	@param parser:			log parser object
	@param nTRs:			number of TRs, will default to the one in the parser
	@param compressions:	number of compressions feature
	@param space:			make space features?
	@param time:			make time features?
	@param downsampling:	number of samples to downsample to, defaults to number of TRs, 0 to not downsample
	@param resampler:		resampler function to use
	@param useTickValues:	use ticks to compute features isntead of TRs?
	@param eyetrackingTRs:	number of TRs during eyetracking calib whose features can be zeroed out in the resampled features
	@param names:				return names of features instead of the values?
	@return:
	"""
	if names:
		out = []
		if space:
			for c in compressions:
				out.append('Route Phase Space {} cycles phase 0'.format(c))
				out.append('Route Phase Space {} cycles phase 90'.format(c))
		if time:
			for c in compressions:
				out.append('Route Phase Time {} cycles phase 0'.format(c))
				out.append('Route Phase Time {} cycles phase 90'.format(c))
		return out

	if nTRs is None:
		nTRs = parser.nTRs

	if useTickValues:
		positions = parser.RawPlayerPositions(nTRs)[:, :2]  # drop z
		isSegment = parser.GetRawIsSegment(nTRs)
	else:
		positions = parser.GetPlayerPositions(nTRs)[:, :2]  # drop z
		isSegment = parser.GetIsSegment(nTRs)


	nFeatures = len(compressions) * 2 * (space + time)  # multiple by 2 because sine + cosine

	rampUpSpace = MakeSpaceRamp(positions, isSegment, parser, nTRs)
	rampUpTime = MakeTimeRamp(isSegment, parser, nTRs)

	out = numpy.zeros([len(isSegment), nFeatures])
	if space:
		spaceLinear = rampUpSpace * 2 * numpy.pi
		for i in range(len(compressions)):
			out[:, i * 2] = numpy.sin(spaceLinear * compressions[i])
			out[:, i * 2 + 1] = numpy.cos(spaceLinear * compressions[i])
	if time:
		timeLinear = rampUpTime * 2 * numpy.pi
		offset = 0 if (not space) else len(compressions) * 2
		for i in range(len(compressions)):
			out[:, i * 2 + offset] = numpy.sin(timeLinear * compressions[i])
			out[:, i * 2 + 1 + offset] = numpy.cos(timeLinear * compressions[i])

	out[isSegment < 1, :] = 0  # cosines need to be zeroed out if not down during up/down-sampling

	if downsampling is None:
		downsampling = nTRs

	if (downsampling > 0) and (downsampling != out.shape[0]):
		downsampled = numpy.zeros([downsampling, nFeatures])
		for i in range(nFeatures):
			downsampled[:, i] = resampler(out[:, i], downsampling)
		downsampled[:eyetrackingTRs, :] = 0
		return downsampled

	return out


def MakeHardBinnedRouteProgressionFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None,
										   bins: [List[int], int] = (1, 2, 4, 8, 12, 16), progression: RouteProgressionType = RouteProgressionType.Space,
										   useTickValues: bool = True, downsampling: Optional[int] = None, resampler: Callable = driveUtilities.MeanResample,
										   eyetrackingTRs: int = 40, names: bool = False) -> Union[numpy.ndarray, List[str]]:
	"""
	Route progression features that are one-hot encoding for bins along the normalized path distance
	Think of as hard bins of 1D place cell features.
	@param parser: 			demo log parser
	@param nTRs: 			number of TRs, will default to the one in the parser
	@param bins: 			numbers(s) of bins to use
	@param progression:		space or time progression?
	@param useTickValues:	use raw frame-wise values?
	@param downsampling:	number of samples to downsample to, defaults to number of TRs, 0 to not downsample
	@param resampler:		resampler function to use
	@param eyetrackingTRs:	number of TRs during eyetracking calib whose features can be zeroed out in the resampled features
	@param names:			return names of features instead of the values?
	@return:
	"""

	if names:
		out = []
		for nBins in bins:
			for b in range(1, nBins + 1):
				out.append('Route Progression {} bin {}/{}'.format(progression._name_, b, nBins))
		return out

	if nTRs is None:
		nTRs = parser.nTRs

	if useTickValues:
		positions = parser.RawPlayerPositions(nTRs)[:, :2]  # drop z
		isSegment = parser.GetRawIsSegment(nTRs)
	else:
		positions = parser.GetPlayerPositions(nTRs)[:, :2]  # drop z
		isSegment = parser.GetIsSegment(nTRs)

	# overloading would be nice here but noooooo we have to use weird recursion
	if ((type(bins) == list) or type(bins) == tuple):
		return numpy.hstack(tuple([MakeHardBinnedRouteProgressionFeatures(parser, nTRs, bin, progression, useTickValues,
																		  downsampling, resampler, eyetrackingTRs) for bin in bins]))

	if progression == RouteProgressionType.Space:
		ramp = MakeSpaceRamp(positions, isSegment, parser, nTRs)
	elif progression == RouteProgressionType.Time:
		ramp = MakeTimeRamp(isSegment, parser, nTRs)
	else:
		raise ValueError('Unknown route progression type {}'.format(progression))
	binEdges = numpy.linspace(0, 1, bins + 1)

	features = numpy.zeros((ramp.shape[0], bins))
	for i in range(bins):
		selection = numpy.logical_and(ramp > binEdges[i], ramp <= binEdges[i + 1])
		features[selection, i] = 1

	if downsampling is None:
		downsampling = nTRs

	if (downsampling > 0) and (downsampling != features.shape[0]):
		downsampled = numpy.zeros([downsampling, bins])
		for i in range(bins):
			downsampled[:, i] = resampler(features[:, i], downsampling)
		downsampled[:eyetrackingTRs, :] = 0
		return downsampled

	return features


def MakeSoftBinnedRouteProgressionFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None,
										   bins: Union[List[int], int] = (1, 2, 4, 8, 12, 16), progression: RouteProgressionType = RouteProgressionType.Space,
										   centeredSoftBins: bool = True, useTickValues: bool = True, downsampling: Optional[int] = None,
										   resampler: Callable = driveUtilities.MeanResample, eyetrackingTRs: int = 40) -> numpy.ndarray:
	"""
	Route progression features that are one-hot encoding of position alonge normalized path distance
	but are soft-binned, i.e. they have a gaussian response profile, so more biologically like place cells
	@param parser: 				demo log parser
	@param nTRs: 				number of TRs, will default to the one in the parser
	@param bins: 				numbers(s) of bins to use
	@param progression:			space or time progression?
	@param centeredSoftBins:	center the soft bins on the hard bin centers, or on the edges if false (will be nBins + 1 features)
	@param useTickValues:		use raw frame-wise values?
	@param downsampling:		number of samples to downsample to, defaults to number of TRs, 0 to not downsample
	@param resampler:			resampler function to use
	@param eyetrackingTRs:		number of TRs during eyetracking calib whose features can be zeroed out in the resampled features
	@return:
	"""
	if nTRs is None:
		nTRs = parser.nTRs

	if useTickValues:
		positions = parser.RawPlayerPositions(nTRs)[:, :2]  # drop z
		isSegment = parser.GetRawIsSegment(nTRs)
	else:
		positions = parser.GetPlayerPositions(nTRs)[:, :2]  # drop z
		isSegment = parser.GetIsSegment(nTRs)

	# overloading would be nice here but noooooo we have to use weird recursion
	if type(bins) == list:
		return numpy.hstack(tuple([MakeSoftBinnedRouteProgressionFeatures(parser, nTRs, bin, progression, useTickValues, centeredSoftBins,
																		  downsampling, resampler, eyetrackingTRs) for bin in bins]))

	if progression == RouteProgressionType.Space:
		ramp = MakeSpaceRamp(positions, isSegment, parser, nTRs)
	elif progression == RouteProgressionType.Time:
		ramp = MakeTimeRamp(isSegment, parser, nTRs)
	else:
		raise ValueError('Unknown route progression type {}'.format(progression))
	binEdges = numpy.linspace(0, 1, bins + 1)

	features = numpy.zeros((ramp.shape[0], bins if centeredSoftBins else bins + 1))
	for i in range(features.shape[1]):
		if centeredSoftBins:
			center = binEdges[i:(i + 2)].mean()
		else:
			center = binEdges[i]
		variance = binEdges[1] / 2.5
		features[:, i] = numpy.exp(-0.5 * (ramp - center) ** 2 / variance ** 2)
	features[isSegment < 1, :] = 0

	if downsampling is None:
		downsampling = nTRs

	if (downsampling > 0) and (downsampling != features.shape[0]):
		downsampled = numpy.zeros([downsampling, bins])
		for i in range(bins):
			downsampled[:, i] = resampler(features[:, i], downsampling)
		downsampled[:eyetrackingTRs, :] = 0
		return downsampled

	return features


def MakeTurnFeatures(string, navSegments, powers = (0.5, 1, 2, 3), includeVRamps = True, extraVRampPowers = (1.0 / 3, 3), TRFactor = 1):
	"""
	Make turn progression features from the strings of turn sequences
	@param string:				str, hand labelled thing of TR and turn directions
	@param navSegments:			array<bool>, is each TR in a navigational segment/sequence
	@param powers:				array<float>, powers to which to raise the ramps
	@param includeVRamps:		bool, include ramps that go to zero at 50% and go back up to 1?
	@param extraVRampPowers:	array<float>, extra powers to which to raise the V ramps to
	@param TRFactor:			int, number of samples in navSegments in 1 TR, used for working with framewise info
	@return:
	"""

	nSamples = len(navSegments)
	TRFactor = int(TRFactor)

	# === parse string ===
	leftTurns = re.findall('[0-9]+ L', string)
	rightTurns = re.findall('[0-9]+ R', string)
	us = re.findall('[0-9\-]+ U', string)
	lefts = []
	rights = []
	uturns = []
	length = nSamples
	for turn in leftTurns:
		start = int(turn[:-2]) * TRFactor
		end = start + 3 * TRFactor
		if end >= length:
			end = length - 1
		lefts += range(start, end)
	for turn in rightTurns:
		start = int(turn[:-2]) * TRFactor
		end = start + 3 * TRFactor
		if end >= length:
			end = length - 1
		rights += range(start, end)
	for turn in us:
		first = int(turn.split('-')[0]) * TRFactor
		second = int(turn.split('-')[1][:-2]) * TRFactor
		uturns += range(first, second)

	# === make into channels ===
	turns = numpy.zeros([nSamples, 3])
	# index as [left, right, u turn]
	turns[lefts, 0] = 1
	turns[rights, 1] = 1
	turns[uturns, 2] = 1

	# turn types in single channel
	turnType = turns.copy()
	for j in range(3):
		turnType[:, j] *= (j + 1)
	turnType = numpy.sum(turnType, 1)

	# make generic ramps that are not turn-specific
	segments = numpy.logical_and(navSegments, turnType == 0).astype(numpy.float32)
	rampUp = numpy.zeros_like(segments, numpy.float32)
	rampDown = numpy.zeros_like(segments, numpy.float32)
	rampDown[-1] = 1  # equalize a 1 offset for normalization. There's always a destination at the end anyways
	for i in range(1, len(rampUp)):
		if segments[i] == 0:
			continue
		else:
			rampUp[i] = rampUp[i - 1] + 1
	for i in range(len(rampUp) - 2, 0, -1):
		if segments[i] == 0:
			continue
		else:
			rampDown[i] = rampDown[i + 1] + 1

	# scale the ramps
	scale = 1
	for i in range(1, len(rampUp)):
		if rampDown[i - 1] == 0 and rampDown[i] > 0:  # start of a sequence
			scale = rampDown[i]  # and this value of rampdown has the max value to scale to
		rampUp[i] /= scale
		rampDown[i] /= scale

	# get next turn
	nextTurn = numpy.zeros(nSamples)
	for i in range(nSamples - 2, 0, -1):
		if turnType[i] == 0:
			nextTurn[i] = nextTurn[i + 1]
		else:
			nextTurn[i] = turnType[i]

	# split ramps up
	turnRamps = numpy.zeros([nSamples, 6])
	# store next turn features (essentially) ramp to the 0 th power, but want the zeros to stay zero
	nextTurnFeatures = numpy.zeros([nSamples, 3])
	for turn in range(3):
		turnRamps[nextTurn == turn + 1, turn * 2] = rampUp[nextTurn == turn + 1]
		turnRamps[nextTurn == turn + 1, turn * 2 + 1] = rampDown[nextTurn == turn + 1]
		nextTurnFeatures[nextTurn == turn + 1, turn] = 1
		nextTurnFeatures[numpy.logical_not(segments), turn] = 0

	turnPowers = []
	for power in powers:
		turnPowers.append(turnRamps ** power)
	turnsRampWithPowers = numpy.hstack(turnPowers)

	turnsFeatures = numpy.hstack((turns, turnsRampWithPowers, nextTurnFeatures))

	if includeVRamps:
		starts = numpy.where(rampDown == 1)[0]
		rampDiffs = numpy.ones_like(rampUp) * -1
		rampDiffs[:-1] = numpy.diff(rampUp)
		ends = numpy.where(rampDiffs < 0)[0]

		rampV = numpy.zeros(rampDown.shape)

		for i in range(len(starts)):
			start = starts[i]
			end = ends[i]
			halfway = (start + end) / 2.0
			halfLength = halfway - start
			for j in range(start, end + 1):
				if j < halfway:
					rampV[j] = 1 - (j - start) / halfLength
				else:
					rampV[j] = 1 - (end - j) / halfLength

		rampVpowers = numpy.zeros([len(rampV), len(powers) + len(extraVRampPowers)])
		for i in range(len(powers)):
			rampVpowers[:, i] = rampV ** powers[i]
		if len(extraVRampPowers) > 0:
			for i in range(len(extraVRampPowers)):
				rampVpowers[:, i + len(powers)] = rampV ** powers[i]

		out = numpy.hstack((turnsFeatures, rampVpowers))
		del turnsFeatures
		return out

	return turnsFeatures


def MakeSpatialTurnFeatures(position, turnString, isSegment, powers = (1.0 / 3.0, 0.5, 1, 2, 3), includeVRamps = True, TRFactor = 1):
	"""
	Like MakeTurnFeatures, but based of spatial progression to the next turn and not time progression
	@param position: 		[n x 1+] array, position over time
	@param turnString: 		str, hand labelled thing of turns
	@param isSegment: 		array<float>, is each TR in a navigation segment
	@param powers: 			list<float>, powers to raise the features to
	@param includeVRamps: 	bool, include inverting ramps
	@param TRFactor:		int, number of samples in navSegments in 1 TR, used for working with framewise info
	@return:
	"""

	timeFeatures = MakeTurnFeatures(turnString, isSegment, TRFactor = TRFactor) # because I'm lazy, we use the time ramps to help us

	nFeatures = 7 if includeVRamps else 6  # left, right, and u-turn x 2 for up down ramps, plus generic for V
	ramps = numpy.zeros([position.shape[0], nFeatures])
	for turn in range(3):
		diffs = numpy.abs(numpy.insert(numpy.diff(position, 1, 0), 0, 0, 0))  # insert to keep same number of TRs
		for j in range(1, diffs.shape[0]):
			if timeFeatures[j, 27 + turn]:
				diffs[j, :] += diffs[j - 1, :]
			else:
				diffs[j, :] = 0
		distanceTravelled = numpy.sqrt(diffs[:, 0] ** 2 + diffs[:, 1] ** 2) / 100  # X-Y distances only
		rampUp = distanceTravelled.copy()
		normalizer = 0
		for i in range(rampUp.shape[0] - 1, 1, -1):
			if (normalizer == 0):
				normalizer = rampUp[i]
			if (rampUp[i] != 0):
				rampUp[i] /= normalizer
			else:
				normalizer = 0
		ramps[:, turn] = rampUp
		rampDown = 1 - rampUp
		for i in range(len(rampDown) - 1):
			if (rampDown[i] == 1) and (rampDown[i + 1] == 1):
				rampDown[i] = 0
		ramps[:, turn + 3] = rampDown

	if includeVRamps:
		# generic ramp up/down to make v ramps
		rampUp = numpy.sum(ramps[:, :3], 1)
		rampV = numpy.abs(0.5 - rampUp) * 2
		temp = rampV.copy()
		for i in range(1, len(rampV) - 1):
			if (temp[i] == 1) and (temp[i + 1] == 1) and (temp[i - 1] == 1):
				rampV[i] = 0
		rampV[0] = 0
		ramps[:, 6] = rampV

	if (ramps.shape[0] < timeFeatures.shape[0]):
		ramps = numpy.vstack([ramps, numpy.zeros([timeFeatures.shape[0] - ramps.shape[0], ramps.shape[1]])])

	# the first two are indicator variables for whether the subject is in a turn and the next upcoming turn
	features = [timeFeatures[:, :3], timeFeatures[:, 27:30]] + [numpy.power(ramps, power) for power in powers]
	return numpy.hstack(tuple(features))


def MakeTurnPhaseSpaceFeatures(parser: NavigationDemoLogParser, turnString: str, nTRs: Optional[int] = None,
							   compressions: List[int] = [1, 2, 4, 8], resampler: Callable = signal.resample,
							   names: bool = False):
	"""
	Makes phase-based space turn features
	@param parser: 			driving parser
	@param turnString: 		turn string that's been manually labelled
	@param nTRs: 			number of TRs, if None will let parser decide
	@param compressions: 	compressions of the phase features to use
	@param resampler: 		resampling function
	@param names:			return names of features instead of the values?
	@return:
	"""

	if names:
		out = []
		for turnType in ['Left turns', 'Right turns', 'U-Turn']:
			for c in compressions:
				out.append('Turns Phase space {} {} cycles phase 0'.format(turnType, c))
				out.append('Turns Phase space {} {} cycles phase 90'.format(turnType, c))
		return out

	nFeatures = len(compressions) * 6
	if (nTRs is None):
		nTRs = parser.nTRs

	isSegment = parser.GetRawIsSegment(nTRs)
	position = parser.RawPlayerPositions(nTRs)


	TRFactor = len(isSegment) / nTRs
	out = numpy.zeros([len(isSegment), nFeatures])
	linearFeatures = MakeSpatialTurnFeatures(position, turnString, isSegment, powers = [1], TRFactor = TRFactor)

	for turnType in range(3):
		linear = linearFeatures[:, 6 + turnType] * 2 * numpy.pi		# the ramp features start at 6
		mask = (linear > 0).astype(float)
		for i in range(len(mask) - 1):
			if mask[i + 1] > 0 and mask[i] == 0:
				mask[i] = 1
		for i in range(len(compressions)):
			out[:, turnType * len(compressions) * 2 + i * 2] = numpy.sin(linear * compressions[i])
			out[:, turnType * len(compressions) * 2 + i * 2 + 1] = numpy.cos(linear * compressions[i])
			out[mask < 1, turnType * len(compressions) * 2 + i * 2 + 1] = 0

	linearTimeFeatures = MakeTurnFeatures(turnString, isSegment, TRFactor = TRFactor)
	out[isSegment == 0, :] = 0  # zero out the bits not in segments
	isInTurn = numpy.sum(linearTimeFeatures[:, :3], 1)  # these are indicator variables that the subject is in a turn
	out[isInTurn > 0, :] = 0  # zero out the bits where the subject is in a turn

	downsampled = numpy.zeros([nTRs, nFeatures])
	for i in range(nFeatures):
		downsampled[:, i] = resampler(out[:, i], nTRs)
	return downsampled


def MakeTurnPhaseTimeFeatures(parser: NavigationDemoLogParser, turnString: str, nTRs: Optional[int] = None,
							  compressions: List[int] = [1, 2, 4, 8], resampler: Callable = signal.resample,
							  names: bool = False):
	"""
	Makes phase-based space turn features
	@param parser: 			driving parser
	@param turnString: 		turn string that's been manually labelled
	@param nTRs: 			number of TRs, if None will let parser decide
	@param compressions: 	compressions of the phase features to use
	@param resampler: 		resampling function
	@param names:			return names of features instead of the values?
	@return:
	"""
	if names:
		out = []
		for turnType in ['Left turns', 'Right turns', 'U-Turn']:
			for c in compressions:
				out.append('Turns Phase time {} {} cycles phase 0'.format(turnType, c))
				out.append('Turns Phase time {} {} cycles phase 90'.format(turnType, c))
		return out

	nFeatures = len(compressions) * 6
	isSegment = parser.GetRawIsSegment(nTRs)

	if (nTRs is None):
		nTRs = parser.nTRs

	TRFactor = len(isSegment) / nTRs
	out = numpy.zeros([len(isSegment), nFeatures])
	linearTimeFeatures = MakeTurnFeatures(turnString, isSegment, TRFactor = TRFactor)

	for turnType in range(3):
		linear = linearTimeFeatures[:, 9 + turnType * 2] * 2 * numpy.pi
		mask = (linear > 0).astype(float)
		for i in range(len(mask) - 1):
			if mask[i + 1] > 0 and mask[i] == 0:
				mask[i] = 1
		for i in range(len(compressions)):
			out[:, turnType * len(compressions) * 2 + i * 2] = numpy.sin(linear * compressions[i])
			out[:, turnType * len(compressions) * 2 + i * 2 + 1] = numpy.cos(linear * compressions[i])
			out[mask < 1, turnType * len(compressions) * 2 + i * 2 + 1] = 0

	out[isSegment == 0, :] = 0  # zero out the bits not in segments
	isInTurn = numpy.sum(linearTimeFeatures[:, :3], 1)  # these are indicator variables that the subject is in a turn
	out[isInTurn > 0, :] = 0  # zero out the bits where the subject is in a turn

	downsampled = numpy.zeros([nTRs, nFeatures])
	for i in range(nFeatures):
		downsampled[:, i] = resampler(out[:, i], nTRs)
	return downsampled


def MakeRouteStartAndEndFeatures(parser: NavigationDemoLogParser, TRsAfterStart: int = 5, TRsBeforeEnd: int = 5,
								 TRsAfterEnd: int = 2, nTRs: Optional[int] = None, names: bool = False):
	"""
	Makes indicator features for the first and last few TRs of each route segment
	@param parser: 			driving parser
	@param TRsAfterStart: 	number of TRs to make indicators for after the first TR
	@param TRsBeforeEnd: 	number of TRs before the end to start making indicators for
	@param TRsAfterEnd: 	number of TRs after the end to make indicators for
	@param nTRs: 			number of TRs in the run, if None will let parser decide
	@return:
	"""
	if names:
		out = []
		for i in range(TRsAfterStart):
			out.append('{} TRs after start'.format(i))
		for i in range(TRsBeforeEnd):
			out.append('{} TRs before end'.format(TRsBeforeEnd - i))
		for i in range(TRsAfterEnd):
			out.append('{} TRs since end'.format(i))
		return out

	if (nTRs is None):
		nTRs = parser.nTRs

	numFeatures = TRsAfterStart + TRsBeforeEnd + TRsAfterEnd

	destinations = parser.GetDestinations(nTRs)
	features = numpy.zeros([nTRs, numFeatures])
	TRSinceStart = TRsAfterStart
	TRSinceEnd = TRsAfterEnd
	for TR in range(nTRs):
		if (TR > 0) and (destinations[TR] > destinations[TR - 1]):
			TRSinceStart = 0
		if (TR > 0) and (TR < nTRs - TRsBeforeEnd - 1) and (destinations[TR + TRsBeforeEnd + 1] < destinations[TR + TRsBeforeEnd]):
			TRSinceEnd = -TRsBeforeEnd

		if (TRSinceStart < TRsAfterStart):
			features[TR, TRSinceStart] = 1
		if (TRSinceEnd < TRsAfterEnd):
			features[TR, TRsAfterStart + TRSinceEnd + TRsBeforeEnd] = 1

		TRSinceStart += 1
		TRSinceEnd += 1

	return features