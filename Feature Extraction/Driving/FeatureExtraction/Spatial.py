from typing import List, Optional, Tuple

from Driving.DrivingDemoLogParser import DrivingDemoLogParser
from shapely.geometry import Polygon, MultiPolygon, LineString
try:
	from shapely.ops import cascaded_union as Union
except ImportError:
	from shapely.ops import unary_union as Union
import numpy
import multiprocessing

from Driving.Geometry import GeneratePolarBinPoints, GenerateHardBinPoints, MakeBinPolygons
from ..NavigationDemoLogParser import NavigationDemoLogParser, DrivingDemoLogParserBase
from ..driveUtilities import parallelize
from .. import Geometry

TWO_PI = numpy.pi * 2

def LoadTownMediumRoadBoxes() -> List[List[Tuple]]:
	"""
	Load road boxes for affordances for town medium
	@return: list of bounding boxes for roads
	"""
	import cottoncandy
	cloud = cottoncandy.get_interface('glab-tzhang', verbose = False)
	roadBoxes = cloud.download_raw_array('driving/20190212TZ+20190313TZ/new-affordances/roads.rpy')
	boxes = []
	for box in range(roadBoxes.shape[0]):
		boxes.append([tuple(roadBoxes[box, i, :]) for i in range(roadBoxes.shape[1])])
	return boxes


def GetAffordance(position: numpy.ndarray, view: numpy.ndarray, regions: [List[List[Tuple]], MultiPolygon], minDistance: float = 250,
				  maxDistance: float = 10000, distanceBins: int = 10, angleBins: int = 16,
				  flatten: bool = True, destination: Optional[numpy.ndarray] = None) -> numpy.ndarray:
	"""
	Get the affordance at a particular point and view orientation in which the value each bin is the
	fraction of overlap with the given regions
	@param position: 		length 2 x, y position
	@param view: 			length 2 x, y view vector
	@param regions: 		regions used to calculate affordance
	@param minDistance: 	distance in cm to end the first bin at
	@param maxDistance: 	distance in cm to end the last bin at
	@param distanceBins: 	number of distance bins
	@param angleBins: 		number of angle bins
	@param flatten:			reshape 2D features into 1D?
	@param destination:		array to write into, if None, will make a new one
	@return:
	"""

	# convert things to shapely shapes
	if (type(regions) not in [MultiPolygon, Polygon]):
		for i in range(len(regions)):
			polygon = Polygon(regions[i])
			regions[i] = polygon
		regions = Union(regions)

	if destination is None:
		destination = numpy.ones([distanceBins, angleBins]) if not flatten else numpy.ones([distanceBins * angleBins])  # 1 is no overlap, 0 is fully overlapping
	# generate the vertices for the bins in allocentric space
	points = GenerateHardBinPoints(minDistance, maxDistance, distanceBins, angleBins, position, view)
	# generate polygons for the bins, consecutive near->far distances, starting at forward and going clockwise
	bins = MakeBinPolygons(points, angleBins, distanceBins, position)
	for d in range(distanceBins):
		for a in range(angleBins):
			if (bins[a][d].intersects(regions)):
				aRot = a + 0  # because of the way I index the angle bins, they're off by one
				if aRot >= angleBins:
					aRot -= angleBins
				if not flatten:
					destination[d, aRot] = regions.intersection(bins[a][d]).area / bins[a][d].area
				else:
					destination[d * angleBins + aRot] = regions.intersection(bins[a][d]).area / bins[a][d].area

	return destination


def MakeAffordanceFeatures(parser: DrivingDemoLogParserBase, regions: List[List[Tuple]] = None, unavailable: bool = False,
						   minDistance: float = 250, maxDistance: float = 10000, distanceBins: int = 10, angleBins: int = 16,
						   integrate: bool = True, nThreads: Optional[int] = None, names: bool = False) -> [numpy.ndarray, List[str]]:
	"""
	Make affordance features from a log parser using the frame-by-frame values
	@param parser: 			navigation log parser object
	@param regions:			regions to be used for calculating affordance
	@param unavailable:		are these un-go-able regions? if false, these are the go-able regions
	@param minDistance:		distance in cm to end the first bin at
	@param maxDistance:		distance in cm to end the last bin at
	@param distanceBins:	number of distance bins
	@param angleBins:		number of angle bins
	@param integrate:		integrate across frames to produce TR-wise features instead of framewise?
	@param nThreads:		number of threads to use, if none, defaults to number of cores
	@param names:			return names of features instead of the values?
	@return: [TR x bins] affordance in which 1 is open, 0 is closed
	"""
	if names:
		out = []
		for d in range(distanceBins):
			for a in range(angleBins):
				out.append('Affordance Distance {} angle {}'.format(d, int(360 / angleBins * a)))
		return out

	positions = parser.RawPlayerPositions()[:, :2]
	views = parser.RawViewVectors()[:, :2]

	# convert things to shapely shapes
	if (type(regions) not in [MultiPolygon, Polygon]):
		for i in range(len(regions)):
			polygon = Polygon(regions[i])
			regions[i] = polygon
		regions = Union(regions)

	nFeatures = distanceBins * angleBins

	def worker(inputs: Tuple[numpy.ndarray, numpy.ndarray]) -> numpy.ndarray:
		"""
		Function for parallelization
		@param inputs: tuple of time by position and view vectors
		@return: affordance features
		"""
		position = inputs[0]
		view = inputs[1]
		out = numpy.zeros([position.shape[0], nFeatures])
		for t in range(position.shape[0]):
			_ = GetAffordance(position[t, :], view[t, :], regions, minDistance, maxDistance, distanceBins,
							  angleBins, True, out[t, :])
		return out

	if nThreads is None:
		nThreads = multiprocessing.cpu_count()

	if nThreads == 1:
		affordance = worker((positions, views))
	else:
		chunks = []
		chunkSize = int(positions.shape[0] / nThreads)
		for i in range(nThreads):
			start = i * chunkSize
			end = start + chunkSize
			if (i == (nThreads - 1)):
				end = positions.shape[0]
			chunks.append((positions[start:end, :], views[start:end, :]))
		affordance = numpy.vstack(tuple(parallelize(worker, chunks, nThreads)))

	if unavailable:
		affordance = 1 - affordance

	if not integrate:
		return affordance

	out = numpy.zeros([parser.nTRs, affordance.shape[1]])
	framesPerTR = parser.FPS * 2.0045
	for TR in range(parser.nTRs):
		start = int(TR * framesPerTR)
		end = int(start + framesPerTR)
		out[TR, :] = numpy.sum(affordance[start:end, :], 0)
	return out


def GetFuturePath(positions: numpy.ndarray, view: numpy.ndarray, minDistance: float = 250, maxDistance: float = 50000,
				  distanceBins: int = 10, angleBins: int = 16, allocentric: bool = False, flatten: bool = True,
				  segments: Optional[numpy.ndarray] = None, timeWindow: int = 0) -> numpy.ndarray:
	"""
	Get an egocentric representation of where to go from here. Like the affordance thing, it is a log-polar representation of the
	immediate world around the subject. The bins here instead are binary and 1s indicate which bin the subject will be in in the future
	@param positions:		[t x 2] array<float>, positions
	@param view:			[t x 2] array<float>, cartesian view vector at each position
	@param minDistance:		float, distance to end the first bin at
	@param maxDistance:		float, maximum distance to go for these immediate affordance bins
	@param distanceBins:	int, number of distance bins to use
	@param angleBins:		int, number of angle bins to use
	@param allocentric:		bool, allocentric bins?
	@param flatten:			bool, flatten returns to 2D [t x n] shape?
	@param segments:		[t x 1] array<bool>?, segments for taxi driver task, basically places a cap on how far to look into the future time-wise
	@param timeWindow:		int, number of TRs to look into in the future, if 0, will look as far as it can, if fewer TRs in route than window, then that will be used isntead
	@return:	[t x distanceBins x angleBins] which egocentric bin we'll go to in the future
	"""

	if segments is None:
		print('Warning: no segments information provided, will search indefinitely into future.')

	# generate the vertices for the bins in ego space
	egoCentricPoints = GeneratePolarBinPoints(minDistance, maxDistance, distanceBins, angleBins) # polar points

	# convert view to polar
	view = Geometry.cart2polar(view)

	futurePos = numpy.zeros([positions.shape[0], distanceBins, angleBins]) if not flatten else numpy.zeros([positions.shape[0], distanceBins * angleBins])
	for TR in range(positions.shape[0] - 1):	# -1 because the last TR does not have a future
		points = egoCentricPoints.copy()  # deep copy since these are different per TR
		# move points to the global frame using this
		rotation = numpy.pi / 2					# up is the canonical direction, so the angle 0 needs to be rotated
		rotation += view[TR, 0] - numpy.pi / 2	# get difference
		points[:, 0] += rotation				# rotate to canonical directions

		points = Geometry.polar2cart(points)	# convert to cartesian points
		points[:, 0] += positions[TR, 0]  		# move to viewer position
		points[:, 1] += positions[TR, 1]

		# generate polygons for the bins, consecutive near->far distances, starting at forward and going clockwise
		bins = []
		for a in range(angleBins):
			bins.append([])
		for a in range(angleBins):			# a is clockwise-most side of the bin
			for d in range(distanceBins):	# d is the far side of the bin
				binVertices = []
				if (d == 0):
					binVertices.append(positions[TR, :])
					binVertices.append(points[a * distanceBins, :])
					binVertices.append(points[(a - 1) * distanceBins, :])
				else:
					binVertices.append(points[a * distanceBins + d - 1, :])
					binVertices.append(points[a * distanceBins + d, :])
					binVertices.append(points[(a - 1) * distanceBins + d, :])
					binVertices.append(points[(a - 1) * distanceBins + d - 1, :])
				bins[a].append(Polygon(binVertices))

		pathCoords = [positions[TR, :] + Geometry.polar2cart(view[TR, :])]
		timeEnd = TR + timeWindow if timeWindow > 0 else positions.shape[0]
		if timeEnd > positions.shape[0]:
			timeEnd = positions.shape[0]
		for i in range(TR + 1, timeEnd):		# take the paths in the future up to the point in which it goes beyond the furthest bin, or the time window, whicheever is the earliest
			pathCoords.append(positions[i, :])	# and construct a line shape
			if (numpy.linalg.norm(positions[i, :] - positions[TR, :]) > maxDistance):
				break
			if (segments is not None and not segments[i]):
				break
		path = LineString(pathCoords)				# segment connecting here to all future locations
		for d in range(distanceBins):
			for a in range(angleBins):
				if (path.intersects(bins[a][d])):	# and see which bins that line intersects
					if not flatten:
						futurePos[TR, d, a] = 1
					else:
						futurePos[TR, d * angleBins + a] = 1

	return futurePos


def MakeFuturePathFeatures(parser: DrivingDemoLogParserBase, minDistance: float = 250, maxDistance: float = 10000,
						   distanceBins: int = 10, angleBins: int = 16, integrate: bool = True,
						   names: bool = False) -> [numpy.ndarray, List[str]]:
	"""
	Makes future path representations in egocentric space with log-polar bins. Computed on a frame-by-frame basis,
	unlike the previous versions of this that are computed on a TR basis using average positions. Cannot be parallelized
	due to the look-ahead nature.
	@param parser:			driving log parser object
	@param minDistance:		float, distance to end the first bin at
	@param maxDistance:		float, maximum distance to go for these immediate affordance bins
	@param distanceBins:	int, number of distance bins to use
	@param angleBins:		int, number of angle bins to use
	@param integrate:		integrate across frames to produce TR-wise features instead of framewise?
	@param names:			return names for each of the bins instead of the values?
	@return:	TR-wise features
	"""
	if names:
		out = []
		for d in range(distanceBins):
			for a in range(angleBins):
				out.append('Future Path Distance {} angle {}'.format(d, int(360 / angleBins * a)))
		return out

	positions = parser.RawPlayerPositions()[:, :2]
	views = parser.RawViewVectors()[:, :2]
	isSegment = None
	if isinstance(parser, NavigationDemoLogParser) or isinstance(parser, DrivingDemoLogParser):
		isSegment = parser.GetRawIsSegment()

	futurePath = GetFuturePath(positions, views, minDistance, maxDistance, distanceBins, angleBins, False,
							   True, isSegment)

	if not integrate:
		return futurePath

	out = numpy.zeros([parser.nTRs, futurePath.shape[1]])
	framesPerTR = parser.FPS * 2.0045
	for TR in range(parser.nTRs):
		start = int(TR * framesPerTR)
		end = start + int(framesPerTR)
		out[TR, :] = numpy.sum(futurePath[start:end, :], 0)
	return out


def MakeHeadDirectionFeatures(parser: DrivingDemoLogParserBase, nTRs: int = None, compression: int = 6,
							  names: bool = False) -> [numpy.ndarray, List[str]]:
	"""
	Makes head direction phase features
	@param parser: 		log parser
	@param nTRs: 		number of TRs, if None let parser decide
	@param compression: n-fold compression
	@param names:		return names for each of the bins instead of the values?
	@return:	[TR x 2] head direction features
	"""
	if names:
		return ['Head direction 6-fold phase 0',
				'Head direction 6-fold phase 90']

	if nTRs is None:
		nTRs = parser.nTRs
	rotation = parser.GetPlayerRotations(nTRs)[:, 2] + 180
	features = numpy.zeros([nTRs, 2])
	features[:, 0] = numpy.cos(rotation * compression * numpy.pi / 180)
	features[:, 1] = numpy.sin(rotation * compression * numpy.pi / 180)
	return features


def MakeBinnedHeadDirectionFeatures(parser: DrivingDemoLogParserBase, nTRs: int = None,
									binCenters: Tuple[float] = (0, 45, 90, 135, 180, 225, 270, 315),
									names: bool = False) -> [numpy.ndarray, List[str]]:
	"""
	Make head direction binned features
	@param parser: 		log parser
	@param nTRs: 		number of TRs, if None let parser decide
	@param binCenters: 	centers of head direction bins, in angles, do not include 360
	@param names: 		return names instead of the values?
	@return: 	[TX x nBins] head direction features
	"""
	if names:
		return ['Head direction bin {} degree'.format(direction) for direction in binCenters]
	if nTRs is None:
		nTRs = parser.nTRs
	nBins = len(binCenters)

	centers = list(binCenters) + [360]
	centers = numpy.array(centers)

	rotation = parser.RawPlayerRotations()[:, 2]
	features = numpy.zeros([rotation.shape[0], nBins])
	for i in range(rotation.shape[0]):
		angle = numpy.mod(rotation[i],360)
		diffs = numpy.abs(angle - centers)
		index = numpy.argmin(diffs) % nBins
		features[i, index] = 1

	# integrate
	out = numpy.zeros([nTRs, features.shape[1]])
	framesPerTR = parser.FPS * 2.0045
	for TR in range(nTRs):
		start = int(TR * framesPerTR)
		end = start + int(framesPerTR)
		out[TR, :] = numpy.sum(features[start:end, :], 0)

	return out / int(framesPerTR)