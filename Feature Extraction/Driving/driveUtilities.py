from __future__ import print_function
import numpy
import xmltodict
import multiprocessing
from scipy.interpolate import griddata
from typing import List

try:
	import Functions
	import Geometry
except:
	from . import Functions
	from . import Geometry
try:
	from plotly import graph_objs as plots
	from matplotlib import cm as colormaps
except:
	print('No plotly')

from Driving.Geometry import GeneratePolarBinPoints

TWO_PI = 2 * numpy.pi


def TTLnumberingFix(infileName, outfileName = None):
	"""
	Fixes errors in the -TTL.txt files if the TTLs don't start at 0
	@param infileName:		str, file name
	@param outfileName:		str, output file name
	@return:
	"""
	if outfileName is None:
		outfileName = infileName[:-4] + '-fixed.txt'

	with open(infileName, 'r') as infile:
		with open(outfileName, 'w') as outfile:
			isFirstLine = True
			while True:
				line = infile.readline()
				if line == '':
					break
				tokens = line.split()
				TTLnumber = int(tokens[2])
				if isFirstLine:
					isFirstLine = False
					TTLoffset = TTLnumber
				outfile.write("{} {} {}\n".format(tokens[0], tokens[1], TTLnumber - TTLoffset))


def GetBinAngleNames(nBins = 8, featureForNoTarget = False, minAngle = None, maxAngle = None) -> List[str]:
	"""
	Gets the list of names for the bins used in binAngleDataGaussian
	@param nBins: 				number of bins
	@param featureForNoTarget: 	include a feature for no target?
	@param minAngle:			float?, start of angle bins, min/maxAngle defaults to covering all degrees
	@param maxAngle:			float?, end of angle bins
	@return:
	"""
	if (minAngle is None):
		centers = numpy.linspace(TWO_PI, 0, nBins, False)  # backwards indexing so the angle goes front->right->back->left since angles go ccw
	else:	# if this is not 360, then there needs to be a bin for the end also
		centers = numpy.linspace(maxAngle, minAngle, nBins, False)
	names = []
	for center in centers:
		names.append('{} degrees'.format(int(center * 360 / TWO_PI)))
	if featureForNoTarget:
		names.append('No target')
	return names


def binAngleDataGaussian(data, nBins = 8, stdev = numpy.pi / 8, featureForNoTarget = False, minAngle = None, maxAngle = None):
	"""
	Bins polar vectors into the responses of a set of polar angle gaussians.
	Hilairously, I discovered that the calculations as written only works for 8 direction.... So instead
	Now I fixed it to work for any even number

	@param data:				[n x 2] array, where 0 is angle in rads, 1 is radius
	@param nBins:				int, an even number of bins
	@param stdev:				float, stdev of the guassians
	@param featureForNoTarget:	bool, add a feature for when there is no target?
	@param minAngle:			float?, start of angle bins, min/maxAngle defaults to covering all degrees
	@param maxAngle:			float?, end of angle bins
	@return:
	"""

	# 11/21/17 rewriting this to make sure it works by visualising
	if (minAngle is None):
		centers = numpy.linspace(TWO_PI, 0, nBins, False)  # backwards indexing so the angle goes front->right->back->left since angles go ccw
	else:	# if this is not 360, then there needs to be a bin for the end also
		centers = numpy.linspace(maxAngle, minAngle, nBins, False)
	binResponses = numpy.zeros([data.shape[0], nBins]) if not featureForNoTarget else numpy.zeros([data.shape[0], nBins + 1])

	denominator = 2 * stdev * stdev
	for TR in range(data.shape[0]):
		if (not featureForNoTarget) or (featureForNoTarget and not numpy.isnan(data[TR, 0])):
			for offset in [-TWO_PI, 0, TWO_PI]:  # because of the wraparound in polar space, we shift the direction by two pi and sum the responses on the bins
				numerator = numpy.power((data[TR, 0] + offset - centers), 2)
				binResponses[TR, :nBins] += numpy.exp(-1 * numerator / denominator)
		else:  # want a feature for no current target and this is the case
			binResponses[TR, nBins] = 1

	binResponses[binResponses < 5e-3] = 0
	return binResponses


def binDistanceDataGaussian(data, nBins = 5, centers = numpy.geomspace(100, 25000, 5), stdevs = numpy.geomspace(50, 12500, 5),
							featureForNoTarget = False):
	"""
	Bins distance (scalars) into the responses of a set of gaussians in the distance dimension.
	Other half of binAngleDataGaussian

	@param data:				[n x 2] array, where 0 is angle in rads, 1 is radius
	@param nBins:				number of bins in distance space
	@param centers:				centers of the bins in distance space
	@param stdevs:				stdevs of the bins in distance space
	@param featureForNoTarget:	bool, add a feature for when there is no target?
	@return:
	"""
	bins = []
	for bin in range(nBins):
		denominator = 2 * stdevs[bin] * stdevs[bin]
		numerator = numpy.power((data[:, 1] - centers[bin]), 2)
		yy = numpy.exp(-1 * numerator / denominator)
		yy[yy < 1e-8] = 0
		bins.append(yy)

	features = numpy.vstack(tuple(bins)).transpose()

	if featureForNoTarget:  # add a column for no target
		features = numpy.hstack((features, numpy.zeros([features.shape[0], 1])))
		for TR in range(data.shape[0]):
			if numpy.isnan(data[TR, 0]):
				features[TR, :-1] = 0
				features[TR: -1] = 1

	return features


def binDistanceAnglesGaussian(data, angleBins = 8, angleStdev = numpy.pi / 8, distanceBins = 5, distanceCenters = numpy.geomspace(100, 25000, 5),
							  distanceStdevs = numpy.geomspace(50, 12500, 5), featureForNoTarget = False, minAngle = None, maxAngle = None):
	"""
	Bins the destination vector into the responses of a set of gaussians in polar space. Angles are linearly spaced,
	and distances are log spaces in which closer bins are closer together.

	@param data:				[n x 2] array where 0 is angle, 1 is distance
	@param angleBins:			int, number of angle bins
	@param angleStdev:			float, stdev of angle bins
	@param distanceBins:		int, number of distance bins
	@param distanceCenters:		float[], centers of distance bins
	@param distanceStdevs:		float[], stdevs of distance bins
	@param featureForNoTarget:	bool, include an explicit feature for having no target? If so, will be last feature
	@param minAngle:			float?, start of angle bins, min/maxAngle defaults to covering all degrees
	@param maxAngle:			float?, end of angle bins
	@return:					[n x (angleBins x distanceBins)] response matrix; distances per angle are continguous
	"""
	print('5/14/2020: this is deprecated in favor of the function in FeatureExtraction.Goals')

	angleResponses = binAngleDataGaussian(data, angleBins, angleStdev, False, minAngle, maxAngle)
	distanceResponses = binDistanceDataGaussian(data, distanceBins, distanceCenters, distanceStdevs)
	nFeatures = angleBins * distanceBins
	if featureForNoTarget:  # add one
		nFeatures += 1
	allResponses = numpy.zeros([data.shape[0], nFeatures])
	for angle in range(angleBins):  			# indexed such that all distance bins per angle
		for distance in range(distanceBins):	# are contiguous and are ordered by angles
			allResponses[:, distanceBins * angle + distance] = numpy.multiply(angleResponses[:, angle], distanceResponses[:, distance])
	if featureForNoTarget:						# fill in last feature
		data = numpy.sum(data, 1)
		for i in range(data.shape[0]):
			if numpy.isnan(data[i]) or data[i] == 0:
				allResponses[i, :] = 0  # zero out things
				allResponses[i, -1] = 1
	return allResponses


def sampleDataToPolarHeatmap(data, angles = None, distances = None, nDistances = 20, nAngles = 100):
	"""
	Upsamples the direction vector to be plottable on a polar heatmap

	@param data:			[n x 1] Data
	@param angles: 			[n x 1] theta of each datapoint, assumes angles are continguous for wraparound purposes
	@param distances: 		[n x 1] rad of each datapoint
	@param nDistances: 		index at which datapoints for the theta == 0 point ends for wraparound purposes, i.e. number of distances per angle
	@param nAngles:			int, number of angle bins to grid the data to
	@return: theta, rad, Data	angles, rads, and values of the regridded Data
	"""
	if angles is None:
		angles = numpy.hstack((numpy.zeros(20), numpy.pi * 0.5 * numpy.ones(20), numpy.pi * numpy.ones(20), numpy.pi * 1.5 * numpy.ones(20), TWO_PI * numpy.ones(20)))
	if distances is None:
		# note: not making the visualizations log spaced because the scales would be wayyy off.
		distances = numpy.hstack((range(20), range(20), range(20), range(20), range(20)))
		distances += 1
	theta, rad = numpy.meshgrid(numpy.linspace(0, TWO_PI, 100), range(nDistances))
	data = numpy.hstack((data, data[:nDistances]))  # wrap around 0 to 2 * pi
	data = griddata(numpy.vstack((angles, distances)).transpose(), data, (theta, rad), method = 'linear', fill_value = 0)

	return theta, rad, data


def findMaxNeighbors(array, maximumIndex, wrapLR = True, wrapTB = True):
	"""
	Finds the largest neighbour to the max index in a 2D array
	@param array: 			float[][] to work in
	@param maximumIndex: 	[x, y] of the maximum index
	@param wrapLR:			bool, wrap around left/right when searching?
	@param wrapTB:			bool, wrap around top-bottom when searching?
	@return:	the indices of the larger of two top/bottom and left/right cells adjecent to the maximum
	"""
	left = (maximumIndex[0] - 1 if maximumIndex[0] - 1 >= 0 else array.shape[0] - 1, maximumIndex[1])
	right = (maximumIndex[0] + 1 if maximumIndex[0] + 1 < array.shape[0] else 0, maximumIndex[1])
	top = (maximumIndex[0], maximumIndex[1] + 1 if maximumIndex[1] + 1 < array.shape[1] else 0)
	bottom = (maximumIndex[0], maximumIndex[1] - 1 if maximumIndex[1] - 1 >= 0 else array.shape[1] - 1)

	if not wrapLR and maximumIndex[0] in [0, array.shape[0]]:
		if maximumIndex[0] == 0:
			lr = right
		else:
			lr = left
	else:
		lr = left if array[left[0], left[1]] > array[right[0], right[1]] else right

	if not wrapTB and maximumIndex[1] in [0, array.shape[1]]:
		if maximumIndex[1] == 0:
			tb = top
		else:
			tb = bottom
	else:
		tb = top if array[top[0], top[1]] > array[bottom[0], bottom[1]] else bottom

	return [lr, tb]


def binnedDestinationToVector(binResponses, binAngles, angleStdevs, binDistances, distanceStdevs):
	"""
	Converts the bin responses to the vector that generated the responses

	@param binResponses:			float[angle][distance], responses of the bins
	@param binAngles:				float[], angles at each bin
	@param angleStdevs:				float[], stdevs for each angle bin
	@param binDistances:			float[], distances at each bin
	@param distanceStdevs:			float[], stdevs for each distance bin
	@return:	(angle, distance) of the recovered vector
	"""

	maxIndex = numpy.unravel_index(numpy.argmax(binResponses), binResponses.shape)
	neighbours = findMaxNeighbors(binResponses, maxIndex, wrapTB = False)  # no wrapping in distance dimension
	angleNeighbour = neighbours[0]
	distanceNeighbour = neighbours[1]

	# wrap around the 2 pi thing
	binResponses = numpy.vstack((binResponses, binResponses[0, :]))
	binAngles = numpy.hstack((binAngles, TWO_PI))
	angleStdevs = numpy.hstack((angleStdevs, angleStdevs[0]))

	maxAngleBin = binAngles[maxIndex[0]]
	maxAngleStdev = angleStdevs[maxIndex[0]]
	maxDistanceBin = binDistances[maxIndex[1]]
	maxDistanceStdev = distanceStdevs[maxIndex[1]]

	maxVal = binResponses[maxIndex[0], maxIndex[1]]
	angleNeighbourVal = binResponses[angleNeighbour[0], angleNeighbour[1]]
	distanceNeighbourVal = binResponses[distanceNeighbour[0], distanceNeighbour[1]]

	angle = Functions.getXFromRatioOfTwoGaussians(maxVal / angleNeighbourVal, maxAngleBin, maxAngleStdev,
												  binAngles[angleNeighbour[0]], angleStdevs[angleNeighbour[0]])
	distance = Functions.getXFromRatioOfTwoGaussians(maxVal / distanceNeighbourVal, maxDistanceBin, maxDistanceStdev,
													 binDistances[distanceNeighbour[1]], distanceStdevs[distanceNeighbour[1]])

	return [angle, distance]


def getCurrentSegmentFromFile(positions, segmentsFile, first = True):
	"""
	Like getCurrentSegment, but also handles reading in the bounding boxes from a file

	@param positions: 		[n x 2] array of locations
	@param segmentsFile: 	str, file of the segments
	@param first: 			bool, if in 2 segments, return lowest indexed segment, else highest
	@return: 	[n x 1] list of segment presence at each time point by their indices in the bounding boxes. is -1 if not in a segment
	"""
	roadFile = open(segmentsFile)
	segments = []
	thisSegment = []
	while (True):
		line = roadFile.readline()
		if line == "":
			break;
		elif line[:4] == "Road":
			thisSegment = []
		elif line[:3] == "End":
			segments.append(thisSegment)
		else:
			tokens = line.split(',')
			thisSegment.append((float(tokens[0]), float(tokens[1])))
	roadFile.close()
	return getCurrentSegment(positions, segments, first)


def getCurrentSegment(positions, segmentBoundingBoxes, first = True):
	"""
	Gets what road segment the subject is in

	@param positions: 				[n x 2] array of locations
	@param segmentBoundingBoxes:	list<tuple> of road segments and their consecutive points
	@param first:					bool, if is in 2 segments, return lowest indexed segment, else is highest
	@return:	[n x 1] list of segment presence at each time point by their indices in the bounding boxes. is -1 if not in a segment
	"""

	segments = numpy.zeros(positions.shape[0])
	for i in range(positions.shape[0]):
		presence = -1
		for segment in range(len(segmentBoundingBoxes)):
			if Geometry.isPointInPolygon(positions[i, :2], segmentBoundingBoxes[segment]):
				presence = segment
				if first:
					break
		segments[i] = presence
	return segments.astype(numpy.int32)


def getNextSegment(currentSegments, isSegment = None):
	"""
	At each timepoint, get the NEXT segment that the subject will be going to.
	Can be used recursively to look for the segment after next, etc.

	@param currentSegments:		[n x 1] int of current segments
	@param isSegment:			[n x 1] bool of if the TR is a segment of a trial
	@return:	[n x 1] of next segment, if none, is -1
	"""

	# convert the segment-by-TR to tuples of (startTR, endTR, segment)
	segments = []  # list of tuples
	start = 0  # start TR of presence of this segment
	end = 0  # end TR of presence on this segment
	thisSegment = currentSegments[0]  # index of this current segment
	for TR in range(currentSegments.shape[0]):
		if currentSegments[TR] == thisSegment:
			continue
		else:
			end = TR
			segments.append((start, end, thisSegment))
			start = TR
			thisSegment = currentSegments[TR]
	segments.append((start, currentSegments.shape[0], int(thisSegment)))  # account for the last one

	# shift the segments across the tuples
	nextSegmentsTupleList = []
	for i in range(len(segments) - 1):
		nextSegmentsTupleList.append((segments[i][0], segments[i][1], segments[i + 1][2]))
	nextSegmentsTupleList.append((segments[-1][0], segments[-1][1], -1))

	# rebuild the sequence as an array
	nextSegments = numpy.zeros(currentSegments.shape[0], dtype = numpy.int8)
	for segment in nextSegmentsTupleList:
		nextSegments[segment[0]:segment[1]] = segment[2]

	# fill in the blank TRs in which the subject was in an intersection
	nextVal = -1
	for TR in range(nextSegments.shape[0] - 1, -1, -1):
		if nextSegments[TR] == -1:
			nextSegments[TR] = nextVal
		elif nextSegments[TR] != nextVal:
			nextVal = nextSegments[TR]

	# correct for the TRs where the subject is between nav sequences and have no clear next
	if isSegment is not None:
		hasFuture = False
		lastValue = -1
		for TR in range(nextSegments.shape[0] - 1, -1, -1):
			if not isSegment[TR]:  # reverse start of period without target
				lastValue = nextSegments[TR]
				hasFuture = False
			else:  # during a period
				if nextSegments[TR] != lastValue:
					hasFuture = True  # and is not on the last let
			# process each TR
			if not hasFuture:  # no future segment
				nextSegments[TR] = -1

	return nextSegments


def calcClosestVectorBins(actualVectors, angleBins, distanceCenters, featureForNoTarget = False):
	"""
	Calculated which distance bin each vector is closest to. used for decoding.
	Needs NaNs to indicate no current destination

	@param actualVectors:
	@param angleBins:
	@param distanceCenters:
	@param featureForNoTarget:
	@return:
	"""

	angles = numpy.linspace(0, 2 * numpy.pi, angleBins + 1, True)
	dd, aa = numpy.meshgrid(distanceCenters, angles)
	dd = numpy.reshape(dd, [1, -1])[0, :]
	aa = numpy.reshape(aa, [1, -1])[0, :]
	targetVectors = numpy.vstack((aa, dd)).transpose()
	closestVectors = numpy.zeros(actualVectors.shape[0])

	nBins = angleBins * distanceCenters.shape[0]
	nBinsWithWraparound = (angleBins + 1) * distanceCenters.shape[0]

	vectDiff = numpy.zeros(nBinsWithWraparound)
	for i in range(actualVectors.shape[0]):
		if numpy.isnan(actualVectors[i, 0]):
			closestVectors[i] = nBins
		else:
			for v in range(nBinsWithWraparound):
				vectDiff[v] = numpy.linalg.norm(actualVectors[i, :] - targetVectors[v, :])
			closest = numpy.argmin(vectDiff)
			# because of wraparound
			closestVectors[i] = closest if closest < nBins else closest - distanceCenters.shape[0]

	return closestVectors.astype(numpy.int32)


def ParseMapObjects(fileName, removeLastPointInRegion = False):
	"""
	Parses objects from an output of my map marker
	@param fileName: 				str, name of the file
	@param removeLastPointInRegion:	bool, remove the last point in each region in old double click files?
	@return:
	"""

	class MapObjects:
		def __init__(self):
			self.points = []
			self.rawPoints = []
			self.regions = []
			self.rawRegions = []
			self.pointsName = 'Points'
			self.regionsName = 'Regions'
			self.calibration = []

	out = MapObjects()

	with open(fileName, 'r') as objectsFile:
		root = xmltodict.parse(objectsFile.read())['Map-Data']

	# map calibration values
	topLeftElement = root['Calibration']['Top-Left']
	bottomRightElement = root['Calibration']['Bottom-Right']
	topLeftPoint = [float(topLeftElement['@X']), float(topLeftElement['@Y'])]
	bottomRightPoint = [float(bottomRightElement['@X']), float(bottomRightElement['@Y'])]
	out.calibration.append(topLeftPoint)
	out.calibration.append(bottomRightPoint)

	# read in points
	if 'Point' in root['Points']:
		for point in root['Points']['Point']:
			out.points.append([float(point['X']), float(point['Y'])])
			out.rawPoints.append([float(point['rawX']), float(point['rawY'])])
		out.pointsName = root['Points']['@Description']

	# read in regions
	if 'Region' in root['Regions']:
		for region in root['Regions']['Region']:
			thisRegion = []
			thisRawRegion = []
			points = sorted(region['Point'], key = lambda dictionary: int(dictionary['@Index']))
			if removeLastPointInRegion:
				points = points[:-1]
			for i in range(len(points)):
				thisRegion.append([float(points[i]['X']), float(points[i]['Y'])])
				thisRawRegion.append([float(points[i]['rawX']), float(points[i]['rawY'])])
			out.regions.append(thisRegion)
			out.rawRegions.append(thisRawRegion)
		out.regionsName = root['Regions']['@Description']

	return out


def GetDirectionTunings(weights, nAngleBins, nDistanceBins = 1, weightNorm = 1, distanceFirst = True):
	"""
	Gets preferred direction tunings. Assumes that bins start at 0 and proceed clockwise. Calculates the angle tunings by
	weighted vector sum. The unit vector in cartesian space for each angle bin is weighted by its weight, and then they are
	summed to produce the final vector. The angle of this vector is the preferred angle. The length of this vector reflects
	how spread out the angle weights are (shorter = more variance). Vectors are normalized such that max length is around 1.

	The 1 norm results in a nice max of 1, but an angle between two bins results in a <1 radius
	The 2 norm gives 1 to an angle between two bins, but the max can go over 1, the amount depending on the number of bins

	@param weights:		 	[weights x voxels] array, weights should start at forward and go CW to right, back, then left
	@param nAngleBins:		int, number of direction bins
	@param weightNorm:		int, norm to use to normalize the weight vectors, see numpy.linalg.norm
	@param nDistanceBins:	int, number of distance bins per angles/has this been marginalized yet?
	@param distanceFirst:	bool, are distances contiguous?
	@return:				[2 x voxels] array, preferred directions, first dimension is (angle, radius)
	"""

	if abs(nAngleBins * nDistanceBins - weights.shape[0]) > 1:  # 1 addition no target feature at the end
		print('{} angle bins x {} distance bins != {} weights'.format(nAngleBins, nDistanceBins, weights.shape[0]))
		return

	nVoxels = weights.shape[1]
	if nDistanceBins < 1:
		print('Less than 1 distance bin per angle?')
		return
	elif nDistanceBins == 1:
		angleWeights = weights
	else:
		# marginalize
		# 8/13/18 - not sure if this is indexing correctly when collapsing the weights, as I discovered when trying to visualize the
		# weights ... I am now certain that angles are contiguous instead of the distances
		angleWeights = numpy.zeros([nAngleBins, weights.shape[1]])
		if distanceFirst:  # distance contiguous is easy
			for i in range(nAngleBins):
				start = i * nDistanceBins
				end = (i + 1) * nDistanceBins
				angleWeights[i, :] = numpy.sum(weights[start:end, :], 0)
		else:
			for i in range(nAngleBins):
				angleWeights[i, :] = weights[i, :]
				nextIndex = i + nDistanceBins  # iterate to next bin
				while nextIndex < weights.shape[0]:
					angleWeights[i, :] += weights[nextIndex, :]
					nextIndex += nDistanceBins

	radians = numpy.linspace(TWO_PI, 0, nAngleBins, False)
	vectors = numpy.array([numpy.cos(radians), numpy.sin(radians)])

	weightsNorms = numpy.linalg.norm(angleWeights, weightNorm, 0)

	vectorSums = numpy.dot(vectors, angleWeights)
	out = numpy.zeros([2, nVoxels])
	out[1, :] = numpy.divide(numpy.linalg.norm(vectorSums, 2, 0), weightsNorms)
	# 3/20/18: lab meeting made me look over this again. the retinotopy way was def not correct for what i'm doing
	out[0, :] = numpy.arctan2(vectorSums[1], vectorSums[0])
	out[0, :][out[0, :] < 0] += TWO_PI  # range on atan2 is [-pi, pi]

	return numpy.nan_to_num(out)


def MakeTargetVectorBinResponses(angleBins = 8, angleStdev = numpy.pi / 8, distanceCenters = numpy.geomspace(100, 25000, 5),
								 distanceStdevs = numpy.geomspace(50, 12500, 5), featureForNoTarget = False):
	"""
	Makes vectors that are at the centers of the bins and then generates the bin responses to these vectors.
	Used for matching for decoding.

	@param angleBins:				int, number of angle bins
	@param angleStdev:				float, stdev of angle bins
	@param distanceCenters:			array<float>, centers of distance bins
	@param distanceStdevs:			array<float>, stdevs of the distance bins
	@param featureForNoTarget:		bool, include a no target feature?
	@return:
	"""
	angles = numpy.linspace(0, 2 * numpy.pi, angleBins + 1, True)
	dd, aa = numpy.meshgrid(distanceCenters, angles)
	dd = numpy.reshape(dd, [1, -1])[0, :]
	aa = numpy.reshape(aa, [1, -1])[0, :]
	targetVectors = numpy.vstack((aa, dd)).transpose()
	targetVectors = targetVectors[:-distanceCenters.shape[0], :]  # no need to add no target feature because binDistanceAnglesGaussian takes care of that

	binned = binDistanceAnglesGaussian(targetVectors, angleBins, angleStdev, distanceCenters.shape[0], distanceCenters, distanceStdevs, False)

	if featureForNoTarget:
		out = numpy.zeros([binned.shape[0] + 1, binned.shape[0] + 1])
		out[-1, -1] = 1
		out[:-1, :-1] = binned
		return out
	else:
		return binned


def MakeVisualizationBins(values, angleBins = 8, distanceBins = 12, distanceMin = 250, distanceMax = 3000, labels = None,
						  colormap = 'inferno', minVal = 0, maxVal = 1, distanceFirst = False):
	"""
	Makes bins in plotly for visualizing weights for feature spaces that are parameterized in terms of log-polar egocentric space
	@param values:			[n] array<float>, values for the bins
	@param angleBins:		int, number of angle divisions
	@param distanceBins:	int, number of distance divisions
	@param distanceMin:		float, min distance bin value
	@param distanceMax:		float, max distance bin value
	@param labels:			list<String>?, labels for each bin? If none, defaults to the bin values
	@param colormap:		str, matplotlib colormap specifier
	@param minVal:			float, lower bound of values to plot
	@param maxVal:			float, upper bound of values to plot
	@param distanceFirst:	bool, use distance as the major index? false for affordance and future path, but true for destination vector
	@return:	list<Scatter> to be used in plotly
	"""

	cmap = colormaps.get_cmap(colormap)
	colormap = cmap(range(256))

	position = [0, 0]
	points = GeneratePolarBinPoints(distanceMin, distanceMax, distanceBins, angleBins) # polar points
	rotation = numpy.pi / 2  # up is the canonical direction, so the angle 0 needs to be rotated
	points[:, 0] += rotation  # rotate to canonical directions
	points = Geometry.polar2cart(points)  # convert to cartesian points
	bins = []
	if not labels:
		labels = []
		for i in range(distanceBins * angleBins):
			labels.append('{:.2f}'.format(values[i]))
	values = numpy.clip(values, minVal, maxVal, values)
	for a in range(angleBins):  # a is clockwise-most side of the bin
		for d in range(distanceBins):  # d is the far side of the bin
			binVertices = numpy.zeros([3 + (d > 0), 2])
			if (d == 0):
				binVertices[0, :] = position
				binVertices[1, :] = points[a * distanceBins, :]
				binVertices[2, :] = points[(a - 1) * distanceBins, :]
			else:
				binVertices[0, :] = points[a * distanceBins + d - 1, :]
				binVertices[1, :] = points[a * distanceBins + d, :]
				binVertices[2, :] = points[(a - 1) * distanceBins + d, :]
				binVertices[3, :] = points[(a - 1) * distanceBins + d - 1, :]
			index = d * angleBins + a if not distanceFirst else a * distanceBins + d
			alpha = int(values[index] / maxVal * 255)
			if alpha < 0:
				alpha = 0
			color = 'rgb({}, {}, {})'.format(colormap[alpha, 0], colormap[alpha, 1], colormap[alpha, 2])
			bins.append(plots.Scatter(x = binVertices[:, 0], y = binVertices[:, 1], mode = 'lines', fill = 'toself',
									  fillcolor = color, line = {'color': color}, name = labels[index]))
	return bins


def inRange(number, limits):
	"""
	Determines if a number is within a specified range
	@param number: 	number
	@param limits: 	2-ple of [lower, upper]
	@return:
	"""
	return number >= limits[0] and number <= limits[1]


def MakeHeadDirectionFeatures(headDirections, nAngleBins = 12, stdev = 0.5, threshold = 1e-4, offset = 0):
	"""
	Head direction feature spaces
	@param headDirections: 	[time x allocentric angle]|[t x x-y-z view vector] array, head directions in angles or as vectors
	@param nAngleBins: 		int, number of angle bins
	@param stdev: 			flaot, size of gaussiant stdev as a fraction of angle bin width
	@param threshold:		float, threshold at which values become 0
	@param offset:			float, degrees offset to add to angles
	@return: [time x nAngleBins] head direction features
	"""
	headDirections = numpy.array(headDirections)

	# fuck Y U NO OVERLOAD
	if (len(headDirections.shape) > 1): # convert vector to angle if necessary
		headDirections = Geometry.cart2polar(headDirections, True)[:, 0]

	features = numpy.zeros([headDirections.shape[0], nAngleBins])
	stdev *= 360.0 / nAngleBins
	for i in range(headDirections.shape[0]):
		centers = numpy.linspace(0, 360, nAngleBins + 1) + offset	# add 1 for 360 to wraparound
		value = (centers - headDirections[i]) / stdev
		value = -0.5 * (value ** 2)
		value = numpy.exp(value) # / (stdev * numpy.sqrt(2 * numpy.pi)) no this because we want a nice 1 and dont car about integrating to 1
		value[0] += value[-1]
		features[i, :] = value[:-1]

	features[features < threshold] = 0

	return features


def parallelize(function, iterable, nThreads = multiprocessing.cpu_count()):
	"""
	Parallelizes a function. Copied from pycortex so as to not have that import
	@param function:
	@param iterable:
	@param nThreads:
	@return:
	"""
	inputQueue = multiprocessing.Queue()
	outputQueue = multiprocessing.Queue()
	length = multiprocessing.Value('i', 0)

	def _fill(iterable, nThreads, inputQueue, outputQueue):
		for data in enumerate(iterable):
			inputQueue.put(data)
			length.value += 1
		for _ in range(nThreads * 2):
			inputQueue.put((-1, -1))

	def _func(proc, inputQueue, outputQueue):
		index, data = inputQueue.get()
		while index != -1:
			outputQueue.put((index, function(data)))
			index, data = inputQueue.get()

	filler = multiprocessing.Process(target = _fill, args = (iterable, nThreads, inputQueue, outputQueue))
	filler.daemon = True
	filler.start()
	for i in range(nThreads):
		proc = multiprocessing.Process(target = _func, args = (i, inputQueue, outputQueue))
		proc.daemon = True
		proc.start()

	try:
		iterlen = len(iterable)
	except:
		filler.join()
		iterlen = length.value

	data = [[]] * iterlen
	for _ in range(iterlen):
		index, result = outputQueue.get()
		data[index] = result

	return data


def MeanResample(signal, samples):
	"""
	Downsampling using the mean in each window
	@param signal: 		array, sample to downsample
	@param samples: 	int, number of samples to downsample to
	@return:
	"""
	framesPerSample = int(len(signal) / samples)
	out = numpy.zeros(samples)
	for i in range(samples):
		start = i * framesPerSample
		end = start + framesPerSample
		out[i] = numpy.mean(signal[start:end])
	return out

def HardBinAngles(angles: numpy.ndarray, numBins: int) -> numpy.ndarray:
	"""
	Hard bins angles into a set of bins
	@param angles: 	angles in degrees
	@param numBins: number of bins to use, will be centered on 0
	@return: bin responses to each angle
	"""
	binWidth = 360 / numBins
	shifted = (angles + binWidth / 2) % 360
	indices = (shifted // binWidth).astype(int)
	out = numpy.zeros([angles.shape[0], numBins])
	for i, a in enumerate(indices):
		out[i, a] = 1
	return out