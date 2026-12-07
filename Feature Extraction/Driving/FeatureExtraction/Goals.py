from typing import Tuple, Optional
import numpy
from .. import Geometry, driveUtilities
from .PathIntegration import SoftBinDistances, GetSoftBinDistanceNames
from .Position import GetGridPyramidResponses, GetGridPyramidNames
from ..NavigationDemoLogParser import NavigationDemoLogParser

def MakeDestinationVectorBinnedFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, logDistances: bool = True,
										distanceCenters: numpy.array = numpy.arange(1, 13), distanceStdev: [numpy.array, float] = 0.5,
										angleBins: int = 8, angleStdev: float = numpy.pi / 8, minAngle: float = 0, maxAngle: float = 2 * numpy.pi,
										featureForNoTarget: bool = True, destinationAnchored = False, names: bool = False):
	"""
	Updated version for making soft-binned destination vector features. Key improvements include using the parsers directly
	and also log-transforming the distances first before binning
	By default computes egocentric vector from self to destination. If destinationAnchored = True, calculate vector
	from destination to self in allocentric reference frame instead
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
	@param destinationAnchored:	use destination as origin and compute allocentric vector from destination?
	@param names:				return names of features instead of the values?
	@return:	[TR x bin] responses
	"""

	if names:
		angleNames = driveUtilities.GetBinAngleNames(angleBins, False, minAngle, maxAngle)
		distanceNames = GetSoftBinDistanceNames(distanceCenters)
		out = []
		for angle in angleNames:
			for distance in distanceNames:
				out.append('Vector {} destination {} {}'.format('from' if destinationAnchored else 'to', angle, distance))
		if featureForNoTarget:
			out.append('No target')
		return out

	if destinationAnchored:
		destinationVectorsCartesian = -1 * parser.GetVectorToTarget(nTRs, True)
	else:
		destinationVectorsCartesian = parser.GetVectorToTarget(nTRs)
	destinationVectorsPolar = Geometry.cart2polar(numpy.nan_to_num(destinationVectorsCartesian))

	if logDistances:
		destinationVectorsPolar[:, 1] = numpy.log(destinationVectorsPolar[:, 1] + 1)

	angleResponses = driveUtilities.binAngleDataGaussian(destinationVectorsPolar, angleBins, angleStdev, False, minAngle, maxAngle)
	distanceResponses = SoftBinDistances(destinationVectorsPolar[:, 1], distanceCenters, distanceStdev)

	nFeatures = angleBins * len(distanceCenters)
	if featureForNoTarget: nFeatures += 1

	features = numpy.zeros([destinationVectorsPolar.shape[0], nFeatures])

	for angle in range(angleBins):
		for distance in range(len(distanceCenters)):
			features[:, len(distanceCenters) * angle + distance] = numpy.multiply(angleResponses[:, angle], distanceResponses[:, distance])
	if featureForNoTarget:
		features[:, -1] = (numpy.isnan(destinationVectorsCartesian[:, 0]).astype(float))
		features[features[:, -1] == 1, :-2] = 0	# zero out features just in case

	return features


def MakeDestinationGridFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, featureForNoTarget: bool = True,
								xRange: Tuple[float, float] = (-75000, 105000), yRange: Tuple[float, float] = (-100000, 100000),
								spacings: numpy.ndarray = numpy.array([48000, 24000, 12000, 8000, 4000, 2000, 1000]),
								names: bool = False):
	"""
	Grid cell representations of the locations of the destination. Think grid cells, but instead of where you are,
	it's where you want to go
	@param parser:				navigation log parser objects
	@param nTRs:				number of TRs, if None will let parser decide
	@param featureForNoTarget: 	include a feature for no current target?
	@param xRange: 				range of X over which to calculate grid
	@param yRange: 				range of Y over which to calculate grid
	@param spacings: 			list of cell spacings
	@param names:				return names of the features instead of their values?
	@return: 	[TR x grid] responses
	"""
	if names:
		gridNames = GetGridPyramidNames(spacings, distanceTile = 4)
		if featureForNoTarget:
			gridNames.append('No Target')
		return ['Destination {}'.format(gridCell) for gridCell in gridNames]

	destinations = parser.GetDestinations(nTRs)

	uniqueLocations = numpy.unique(destinations)[1:].astype(numpy.int32)
	destinationLocations = numpy.array([parser.destinationLocations[int(location)] for location in uniqueLocations])
	destinationGridRepresentations = GetGridPyramidResponses(destinationLocations, spacings)
	indices = {}
	for i in range(len(uniqueLocations)):
		indices[uniqueLocations[i]] = i

	# build features
	nFeatures = destinationGridRepresentations.shape[1]
	if featureForNoTarget: nFeatures += 1
	features = numpy.zeros([destinations.shape[0], nFeatures])
	for TR in range(destinations.shape[0]):
		if destinations[TR] > -1:
			features[TR, :destinationGridRepresentations.shape[1]] = destinationGridRepresentations[indices[destinations[TR]], :]
		elif featureForNoTarget:
			features[TR, -1] = 1
	return features