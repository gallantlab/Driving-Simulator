# Landmark features
# from Julie this's rotation project
from enum import Enum, auto
from lxml import etree
from typing import List, Tuple, Dict, Optional
from shapely.geometry import Polygon, MultiPolygon, Point

import numpy

import Driving.Geometry
from . import Geometry, driveUtilities
from Driving.FrameParsers.SpatialSemanticsParser import SpatialSemanticsParser
from .SemanticCategories import SemanticCategories


class LandmarkType(Enum):
	"""
	Types of possible landmarks
	"""
	Bridge 				= 0
	ATM 				= 1
	FerrisWheel 		= 2
	Fence 				= 3
	TacoShop 			= 4
	Library 			= 5
	HotdogStand 		= 6
	GroceryStore 		= 7
	Billboard 			= 8
	Cafe 				= 9
	FoodCourt 			= 10
	FireDepartment 		= 11
	BurgerShop 			= 12
	BasketballCourt 	= 13
	PoliceStation 		= 14
	Antenna 			= 15
	Museum 				= 16
	Lake 				= 17
	Junkpile 			= 18
	IceCreamShop 		= 19
	MusicStore 			= 20
	Playground 			= 21
	CandyShop 			= 22
	ElectronicsShop 	= 23
	Barn 				= 24
	Cabin 				= 25
	PizzaShop 			= 26
	Windmill 			= 27
	Hotel 				= 28
	Farm 				= 29
	TrainStation 		= 30
	Rock 				= 31
	Park 				= 32
	Pub 				= 33
	StreetSign 			= 34
	Flagpole 			= 35
	NoodleShop 			= 36
	Barbershop 			= 37
	HouseNumber 		= 38
	Hedge 				= 39
	Bank 				= 40
	Building 			= 41
	Bar 				= 42
	Plaza 				= 43
	Well 				= 44
	MovieTheatre 		= 45
	ConstructionSite 	= 46
	BowlingAlley 		= 47
	Awning 				= 48
	DeliShop 			= 49
	Sculpture 			= 50
	Hospital 			= 51

	Unknown				= -1


# What semantic segmentation(s) does each hand-picked landmark type count as in Carla?
landmarkSemanticClass = [
	{SemanticCategories.Buildings}, 							# Bridge
	{SemanticCategories.Other}, 								# ATM
	{SemanticCategories.Buildings}, 							# FerrisWheel
	{SemanticCategories.Fences}, 								# Fence
	{SemanticCategories.Other, SemanticCategories.Buildings},	# TacoShop
	{SemanticCategories.Other, SemanticCategories.Buildings},	# Library
	{SemanticCategories.Other}, # HotdogStand
	{SemanticCategories.Other, SemanticCategories.Buildings},	# GroceryStore
	{SemanticCategories.Other}, # Billboard
	{SemanticCategories.Other, SemanticCategories.Buildings}, # Cafe
	{SemanticCategories.Other, SemanticCategories.Buildings}, # FoodCourt
	{SemanticCategories.Other, SemanticCategories.Buildings}, # FireDepartment
	{SemanticCategories.Other, SemanticCategories.Buildings}, # BurgerShop
	{SemanticCategories.Fields}, # BasketballCourt
	{SemanticCategories.Other, SemanticCategories.Buildings}, # PoliceStation
	{SemanticCategories.Other}, # Antenna
	{SemanticCategories.Other, SemanticCategories.Buildings}, # Museum
	{SemanticCategories.Void}, # Lake
	{SemanticCategories.Other}, # Junkpile
	{SemanticCategories.Other, SemanticCategories.Buildings}, # IceCreamShop
	{SemanticCategories.Other, SemanticCategories.Buildings}, # MusicStore
	{SemanticCategories.Other}, # Playground
	{SemanticCategories.Other, SemanticCategories.Buildings}, # CandyShop
	{SemanticCategories.Other, SemanticCategories.Buildings}, # ElectronicsShop
	{SemanticCategories.Buildings}, # Barn
	{SemanticCategories.Buildings}, # Cabin
	{SemanticCategories.Other, SemanticCategories.Buildings}, # PizzaShop
	{SemanticCategories.Buildings}, # Windmill
	{SemanticCategories.Other, SemanticCategories.Buildings}, # Hotel
	{SemanticCategories.Buildings}, # Farm
	{SemanticCategories.Other, SemanticCategories.Buildings}, # TrainStation
	{SemanticCategories.Void, SemanticCategories.Buildings}, # Rock
	{SemanticCategories.Ground, SemanticCategories.Void, SemanticCategories.Fences}, # Park
	{SemanticCategories.Other, SemanticCategories.Buildings}, # Pub
	{SemanticCategories.TrafficSigns}, # StreetSign
	{SemanticCategories.Other}, # Flagpole
	{SemanticCategories.Other, SemanticCategories.Buildings}, # NoodleShop
	{SemanticCategories.Other, SemanticCategories.Buildings}, # Barbershop
	{SemanticCategories.Other}, # HouseNumber
	{SemanticCategories.Fences}, # Hedge
	{SemanticCategories.Other, SemanticCategories.Buildings}, # Bank
	{SemanticCategories.Buildings}, # Building
	{SemanticCategories.Other, SemanticCategories.Buildings}, # Bar
	{SemanticCategories.Fields}, # Plaza
	{SemanticCategories.Other}, # Well
	{SemanticCategories.Other, SemanticCategories.Buildings}, # MovieTheatre
	{SemanticCategories.Buildings}, # ConstructionSite
	{SemanticCategories.Other, SemanticCategories.Buildings}, # BowlingAlley
	{SemanticCategories.Other}, # Awning
	{SemanticCategories.Other, SemanticCategories.Buildings}, # DeliShop
	{SemanticCategories.Other}, # Sculpture
	{SemanticCategories.Other, SemanticCategories.Buildings}, # Hospital

	{SemanticCategories.Void}] #Unknown


class Neighborhoods(Enum):
	"""
	Neighborhoods in TownMedium
	"""
	Outdoors 	= auto()
	EastSide 	= auto()
	Southtown 	= auto()
	Midtown 	= auto()
	RiverSouth 	= auto()
	Nature 		= auto()
	Downtown 	= auto()
	WestSide 	= auto()
	Suburbs 	= auto()
	River 		= auto()


class Landmark(object):
	"""
	Struct for individual landmarks
	"""
	def __init__(this, name: str, location: Tuple[float, float], type: LandmarkType):
		"""
		Constructor
		@param name:		str, name of this landmark
		@param location:	tuple<float, float> x, y coordinates
		@param type:		LandmarkType, type of landmark
		"""
		this.name = name
		this.location = location
		this.type = type


class Neighborhood(object):
	"""
	Struct for a neighborhood
	"""
	def __init__(this, name: str, triggerBoxes: List[Polygon]):
		"""
		Constructor
		@param name:			str, name of this neighborhood
		@param triggerBoxes: 	list<Polygon), all triggerboxes
		"""
		this.name = name
		if len(triggerBoxes) == 1:
			this.boundary = triggerBoxes[0]
		else:
			this.boundary = MultiPolygon(triggerBoxes)
			if not this.boundary.is_valid:	# MultiPolygons are not valid if there are overlapping sub-boxes
				this.boundary = MultiPolygon([this.boundary.buffer(0)])	# buffer() cleans things up


def LoadLandmarksAndNeighborhoods(file: str) -> Tuple[List[Landmark], List[Neighborhood]]:
	"""
	Loads landmarks from a XML file of actors
	@param file:	str, file name
	@return:	tuple<list<Landmark>, list<Neighborhood>, list of landmarks
	"""
	data = etree.parse(file)
	actors = data.findall('Actor')

	landmarks = []
	neighborhoods = {}		# map<str, list<Polygon>, maps neighborhood names to a list of triggerboxes

	for actor in actors:
		position = tuple(float(value) for value in actor.get('Position').split(',')[:2])
		name = actor.get('Name')	# unique UE4 name of the underlying 3D object
		tags = [tag.text for tag in actor.findall('Tag')]
		actorType = tags[0] if tags[0] not in ['Neighborhood', 'Landmark'] else tags[1]	# category tag of this object
		if 'Extent' in actor.attrib.keys():
			# has dimension and thus is a neighborhood
			extents = tuple(float(value) for value in actor.get('Extent').split(',')[:2])
			x = position[0]
			y = position[1]
			xRadius = extents[0]
			yRadius = extents[1]
			points = [(x - xRadius, y - yRadius),
					  (x - xRadius, y + yRadius),
					  (x + xRadius, y + yRadius),
					  (x + xRadius, y + yRadius)]
			if actorType not in neighborhoods.keys():
				neighborhoods[actorType] = []
			neighborhoods[actorType].append(Polygon(points))
		else:
			type = None
			if actorType == 'bridge':
				type = LandmarkType.Bridge
			elif actorType == 'atm':
				type = LandmarkType.ATM
			elif actorType == 'ferris_wheel':
				type = LandmarkType.FerrisWheel
			elif actorType == 'fence':
				type = LandmarkType.Fence
			elif actorType == 'taco':
				type = LandmarkType.TacoShop
			elif actorType == 'library':
				type = LandmarkType.Library
			elif actorType == 'Hotdog Stand':
				type = LandmarkType.HotdogStand
			elif actorType == 'groceries':
				type = LandmarkType.GroceryStore
			elif actorType == 'billboard':
				type = LandmarkType.Billboard
			elif actorType == 'cafe':
				type = LandmarkType.Cafe
			elif actorType == 'Food Court':
				type = LandmarkType.FoodCourt
			elif actorType == 'fire':
				type = LandmarkType.FireDepartment
			elif actorType == 'burger':
				type = LandmarkType.BurgerShop
			elif actorType == 'basketball':
				type = LandmarkType.BasketballCourt
			elif actorType == 'police':
				type = LandmarkType.PoliceStation
			elif actorType == 'antenna':
				type = LandmarkType.Antenna
			elif actorType == 'museum':
				type = LandmarkType.Museum
			elif actorType == 'lake':
				type = LandmarkType.Lake
			elif actorType == 'junkpile':
				type = LandmarkType.Junkpile
			elif actorType == 'icecream':
				type = LandmarkType.IceCreamShop
			elif actorType == 'music':
				type = LandmarkType.MusicStore
			elif actorType == 'playground':
				type = LandmarkType.Playground
			elif actorType == 'candy':
				type = LandmarkType.CandyShop
			elif actorType == 'electronics':
				type = LandmarkType.ElectronicsShop
			elif actorType == 'barn':
				type = LandmarkType.Barn
			elif actorType == 'cabin':
				type = LandmarkType.Cabin
			elif actorType == 'pizza':
				type = LandmarkType.PizzaShop
			elif actorType == 'windmill':
				type = LandmarkType.Windmill
			elif actorType == 'hotel':
				type = LandmarkType.Hotel
			elif actorType == 'farm':
				type = LandmarkType.Farm
			elif actorType == 'train_station':
				type = LandmarkType.TrainStation
			elif actorType == 'rock':
				type = LandmarkType.Rock
			elif actorType == 'park':
				type = LandmarkType.Park
			elif actorType == 'pub':
				type = LandmarkType.Pub
			elif actorType == 'Street Sign':
				type = LandmarkType.StreetSign
			elif actorType == 'flagpole':
				type = LandmarkType.Flagpole
			elif actorType == 'Noodles':
				type = LandmarkType.NoodleShop
			elif actorType == 'barber':
				type = LandmarkType.Barbershop
			elif actorType == 'address':
				type = LandmarkType.HouseNumber
			elif actorType == 'hedge':
				type = LandmarkType.Hedge
			elif actorType == 'bank':
				type = LandmarkType.Bank
			elif actorType == 'building':
				type = LandmarkType.Building
			elif actorType == 'bar':
				type = LandmarkType.Bar
			elif actorType == 'plaza':
				type = LandmarkType.Plaza
			elif actorType == 'well':
				type = LandmarkType.Well
			elif actorType == 'movies':
				type = LandmarkType.MovieTheatre
			elif actorType == 'construction':
				type = LandmarkType.ConstructionSite
			elif actorType == 'bowling':
				type = LandmarkType.BowlingAlley
			elif actorType == 'awning':
				type = LandmarkType.Awning
			elif actorType == 'deli':
				type = LandmarkType.DeliShop
			elif actorType == 'sculpture':
				type = LandmarkType.Sculpture
			elif actorType == 'hospital':
				type = LandmarkType.Hospital
			else:
				type = LandmarkType.Unknown
			landmarks.append(Landmark(name, position, type))

	neighborhoodList = []
	for name in neighborhoods.keys():
		neighborhoodList.append(Neighborhood(name, neighborhoods[name]))

	return (landmarks, neighborhoodList)


def SortLandmarks(landmarks: List[Landmark]) -> Dict[LandmarkType, List[Landmark]]:
	"""
	Sorts landmarks according to type
	@param landmarks: list<Landmark> individual landmarks
	@return: dict<LandmarkType, List<landmark>>, landmarks sorted by type
	"""
	out = {}
	for landmark in landmarks:
		if landmark.type not in out.keys():
			out[landmark.type] = []
		out[landmark.type].append(landmark)
	return out


def MakeLandmarkVectorFeatures(position: numpy.ndarray, view: numpy.ndarray, landmarks: [Landmark, List[Landmark]], minDistance: float = 250,
							   maxDistance: float = 10000, distanceBins: int = 8, angleBins: int = 8, softBin: bool = True,
							   distanceStdev: float = 0.5, angleStdev: float = numpy.pi / 8,
							   landmarkCentered: bool = False, collapse: bool = True) -> numpy.ndarray:
	"""
	Makes binned vector features for egocentric landmark representations
	If multiple landmarks are given, aggregates all landmarks into a single set of log polar bin representations
	So if using landmark-centered, should call this function once per landmark
	@param position: 			[n x 2] [t, (x, y)] array, player position across time
	@param view: 				[n x 2] [t, (x, y)] array, player view vector across time
	@param landmarks:			Landmark|list<Landmark>, landmark(s) for which to calculate vectors
	@param minDistance:			float, in cm, distance to first bin, is center if softBin is true, is edge if softBin is false
	@param maxDistance:			float, in cm, distance to the last bin, same center/edge difference as minDisntace
	@param distanceBins:		int, number of distance bins
	@param angleBins:			int, number of angle bins
	@param softBin:				bool, soft or hard bin?
	@param distanceStdev:		float, if softBin, fraction of each bin's size to use as stdev
	@param angleStdev:			float, if softBin, fraction of angle width to use as stdev
	@param landmarkCentered:	bool, use each landmark as the origin of a set of logpolar bins? reverses the reference frame
	@param collapse:			bool, collapse egocentric representations of landmarks into a single set of bins? Does nothing if landmarkCentered is true
	@return:	[t x bins] array, vector representations
	"""

	if landmarkCentered and collapse:
		print('Collapsing allocentric features. Make sure this is what you want')

	# calculate vector to landmarks

	if type(landmarks) == Landmark:		# because this makes thing easier
		landmarks = [landmarks]

	landmarkVectors = []				# egocentric polar vectors from player to landmark
	for landmark in landmarks:
		targetVector = numpy.zeros([position.shape[0], 2])
		for time in range(position.shape[0]):
			if landmarkCentered:
				# landmark-centered has to use allocentric reference frame
				allocentricVector = position[time, :] - landmark.location
				targetVector[time, :] = allocentricVector
			else:
				allocentricVector = landmark.location - position[time, :]
				rotationMatrix = Geometry.rotationMatrix(view[time, :], numpy.array([0, 1]))
				egocentricVector = numpy.dot(rotationMatrix, allocentricVector)
				targetVector[time, :] = egocentricVector
		targetVector = Geometry.cart2polar(targetVector)
		landmarkVectors.append(targetVector)

	if softBin:	# this can be easily fed into the destination vector binning thing
		binResponses = []
		for vector in landmarkVectors:
			binResponses.append(driveUtilities.binDistanceAnglesGaussian(vector, angleBins, angleStdev, distanceBins,
																		 numpy.geomspace(minDistance, maxDistance, distanceBins),
																		 numpy.geomspace(minDistance * distanceStdev, maxDistance * distanceStdev, distanceBins)))

		if len(binResponses) == 1:
			return binResponses[0]
		else:
			if collapse:
				out = binResponses[0]
				for i in range(1, len(binResponses)):
					out += binResponses[i]
				return out
			else:
				return numpy.hstack(tuple(binResponses))
	else:
		points = Driving.Geometry.GenerateHardBinPoints(minDistance, maxDistance, distanceBins, angleBins)
		shapes = Driving.Geometry.MakeBinPolygons(points, angleBins, distanceBins)
		nFeatures = angleBins * distanceBins
		if not collapse:
			nFeatures *= len(landmarkVectors)
		out = numpy.zeros([position.shape[0], nFeatures])
		for v in range(len(landmarkVectors)):
			vector = landmarkVectors[v]
			cartesian = Geometry.polar2cart(vector)
			for time in range(position.shape[0]):
				point = Point(cartesian[time, :])
				for a in range(angleBins):
					for d in range(distanceBins):
						if shapes[a][d].contains(point):
							index = a * distanceBins + d
							if not collapse:
								index += angleBins * distanceBins * v
							out[time, index] += 1
		return out


def MakeNeighborhoodFeatures(position: numpy.ndarray, view: numpy.ndarray, neighborhoods: List[Neighborhood], minDistance: float = 250,
							 maxDistance: float = 5000, distanceBins: int = 8, angleBins: int = 8) -> numpy.ndarray:
	"""
	Very similar to affordance features, how much of each egocentric bin is occupied by a neighborhood
	@param position: 		[n x 2] array, [t, (x, y)] position of subject
	@param view: 			[n x 2] array, [t, (x, y)] gaze vector of subject
	@param neighborhoods:	list<Neighborhood>, list of neighborhood objects
	@param minDistance:		float, distance to end the first bin at
	@param maxDistance:		float, maximum distance to go for these immediate affordance bins
	@param distanceBins:	int, number of distance bins to use
	@param angleBins:		int, number of angle bins to use
	@return:	[n x (bins x neighborhoods)] array, how much of each bin is occupied by each neighborhood
	"""

	# because of my lazy quirk and copying from affordances
	if (position.size > 2):
		features = numpy.zeros([position.shape[0], distanceBins * angleBins * len(neighborhoods)])
		for time in range(position.shape[0]):
			features[time, :] = MakeNeighborhoodFeatures(position[time, :], view[time, :], neighborhoods, minDistance, maxDistance, distanceBins, angleBins)
		return features

	# Generate bins at this time step
	points = Driving.Geometry.GenerateHardBinPoints(minDistance, maxDistance, distanceBins, angleBins, position, view)
	bins: List[List[Polygon]] = Driving.Geometry.MakeBinPolygons(points, angleBins, distanceBins, position)

	# calculate how much neighborhoods overlap
	overlaps = numpy.zeros([len(neighborhoods) * distanceBins * angleBins])
	for i in range(len(neighborhoods)):
		for d in range(distanceBins):
			for a in range(angleBins):
				index = i * distanceBins * angleBins + d * angleBins + a
				if bins[a][d].intersects(neighborhoods[i].boundary):
					overlaps[index] = neighborhoods[i].boundary.intersection(bins[a][d]).area / bins[a][d].area
	return overlaps


def MakeVisibleLandmarkFeatures(position, view, landmarks: [Landmark, List[Landmark]], logFileName: str, semanticsFolder: str,
								depthFolder: str, minDistance: float = 250, spatialSemantics: Optional[numpy.ndarray] = None,
							    maxDistance: float = 10000, distanceBins: int = 8, angleBins: int = 7, softBin: bool = True,
							    distanceStdev: float = 0.5, angleStdev: Optional[float] = None, FOV: float = 110) -> numpy.ndarray:
	"""
	Makes features only for visible landmarks. Basically takes the vector to the landmark, and then compares it against the
	semantic segmentation and depth frames to check whether it's actually visible in the frame and only gives non-zero
	features if the view to the thing is not obstructed. Requires a log file and rendered frames. Assumes raw frames.
	If given existing spatial semantics features, the bins used should be identical to the ones specified here
	@param position: 			[n x 2] [t, (x, y)] array, player position across time
	@param view: 				[n x 2] [t, (x, y)] array, player view vector across time
	@param landmarks:			Landmark|list<Landmark>, landmark(s) for which to calculate vectors
	@param logFileName:			str, name of log file
	@param semanticsFolder:		str, where the semantic segmentation frames are
	@param depthFolder:			str, where the depth map frames are
	@param spatialSemantics:	array?, existing precomputed spatial semantics features from frames
	@param minDistance:			float, in cm, distance to first bin, is center if softBin is true, is edge if softBin is false
	@param maxDistance:			float, in cm, distance to the last bin, same center/edge difference as minDistance
	@param distanceBins:		int, number of distance bins
	@param angleBins:			int, number of angle bins
	@param softBin:				bool, soft or hard bin?
	@param distanceStdev:		float, if softBin, fraction of each bin's size to use as stdev
	@param angleStdev:			float?, if softBin, fraction of angle width to use as stdev
	@param FOV:					float, FOV of the frames
	@return:
	"""

	if spatialSemantics is None:
		spatialSemanticsParser = SpatialSemanticsParser(logFileName, semanticsFolder, depthFolder, FOV)
		spatialSemantics = spatialSemanticsParser.ParseSpatialSemantics(angleBins, numpy.geomspace(minDistance, maxDistance) / 100.0)

	# calculate egocentric vector to landmarks

	if type(landmarks) == Landmark:  # because this makes thing easier
		landmarks = [landmarks]

	landmarkVectors = []  # egocentric polar vectors from player to landmark
	for landmark in landmarks:
		targetVector = numpy.zeros([position.shape[0], 2])
		for time in range(position.shape[0]):
			allocentricVector = landmark.location - position[time, :]
			rotationMatrix = Geometry.rotationMatrix(view[time, :], numpy.array([0, 1]))
			egocentricVector = numpy.dot(rotationMatrix, allocentricVector)
			targetVector[time, :] = egocentricVector
		targetVector = Geometry.cart2polar(targetVector)
		landmarkVectors.append(targetVector)

	binResponses = []
	out = None
	if softBin:	# this can be easily fed into the destination vector binning thing
		for vector in landmarkVectors:
			binResponses.append(driveUtilities.binDistanceAnglesGaussian(vector, angleBins, angleStdev, distanceBins,
																		 numpy.geomspace(minDistance, maxDistance, distanceBins),
																		 numpy.geomspace(minDistance * distanceStdev, maxDistance * distanceStdev, distanceBins),
																		 minAngle = -1 * numpy.deg2rad(FOV / 2), maxAngle = numpy.deg2rad(FOV / 2)))

		out = binResponses[0]
		if len(binResponses) > 1:
			for i in range(1, len(binResponses)):
				out += binResponses[i]
	else:
		points = Driving.Geometry.GenerateHardBinPoints(minDistance, maxDistance, distanceBins, angleBins)
		shapes = Driving.Geometry.MakeBinPolygons(points, angleBins, distanceBins)
		out = numpy.zeros([position.shape[0], angleBins * distanceBins])
		for vector in landmarkVectors:
			cartesian = Geometry.polar2cart(vector)
			for time in range(position.shape[0]):
				point = Point(cartesian[time, :])
				for a in range(angleBins):
					for d in range(distanceBins):
						if shapes[a][d].contains(point):
							out[time, a * distanceBins + d] += 1

	# correct for visibility
	categories = landmarkSemanticClass[landmarks[0].type]
	nCategories = int(max(SemanticCategories)) + 1
	for frame in range(position.shape[0]):
		for a in range(angleBins):
			for d in range(distanceBins):
				isZero = True
				for category in categories:
					categoryBin = a * (d * nCategories) + category
					if spatialSemantics[frame, categoryBin] > 0:
						isZero = False
				if isZero:
					out[frame, a * distanceBins + d] = 0

	return out