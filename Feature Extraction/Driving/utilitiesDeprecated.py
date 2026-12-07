import re

import numpy
from scipy import signal
from shapely.geometry import MultiPolygon, Polygon
try:
	from shapely.ops import cascaded_union as Union
except ImportError:
	from shapely.ops import unary_union as Union

from Driving.Geometry import GenerateHardBinPoints, MakeBinPolygons


def MakeGridResponses(positions, xRange = [-15000, 15000], yRange = [-15000, 15000], spacings = numpy.array([12000, 8000, 4000, 1000, 250])):
	"""
	Proxy to GridCells.getPyramidResponses
	@param positions:
	@param xRange:
	@param yRange:
	@param spacings:
	@return:
	"""
	print('5/14/2020: this is deprecated in favor of the function in FeatureExtraction.Position')
	return GetGridPyramidResponses(positions, xRange, yRange, spacings)


def makeSegmentFeatures(segments, nSegments, featureForNoSegment = False):
	"""
	Turns the 1d segment sequence into a feature timecourse
	@param segments: 	[n x 1] segment sequences
	@param nSegments:	int, total number of possible segments
	@param featureForNoSegment:		bool, give the '-1', not in a segment, a feature? if so, shifts everything up by 1
	@return:	[n x nSegments]
	"""
	nTRs = segments.shape[0]
	if featureForNoSegment:
		nSegments += 1
		segments += 1
	features = numpy.zeros([nTRs, nSegments])
	for t in range(nTRs):
		if segments[t] == -1:
			continue
		features[t, segments[t]] = 1
	return features


def GetAffordances(position, view, unavailableRegions, minDistance = 250, maxDistance = 3000, distanceBins = 8, angleBins = 16, allocentric = False, flatten = True):
	"""
	Using a list of known "un-goable" regions, gets the immediate affordances surrounding the subject by linear-edged log-polar bins
	and intersection with polygons.

	@param position:			[n x 2] array, [(t), x, y] position of observer
	@param view:				[n x 2] array, [(t), x, y] gaze vector of observer
	@param unavailableRegions:	list<list<points>>, regions that one cannot go into
	@param minDistance:			float, distance to end the first bin at
	@param maxDistance:			float, maximum distance to go for these immediate affordance bins
	@param distanceBins:		int, number of distance bins to use
	@param angleBins:			int, number of angle bins to use
	@param allocentric:			bool, allocentric bins?
	@param flatten:				bool, rehape 3D d x a array to 1d?
	@return:	[distanceBins x angleBins] how open is each bin to navigation, angles are consecutive
	"""
	print('This function is deprecated in favor of the the one in FeatureExtraction.Spatial')

	# convert things to shapely shapes
	if (type(unavailableRegions) not in [MultiPolygon, Polygon]):
		for i in range(len(unavailableRegions)):
			polygon = Polygon(unavailableRegions[i])
			unavailableRegions[i] = polygon
		unavailableRegions = Union(unavailableRegions)

	# recursively call itself to get individual affordances per timestep
	if position.size > 2:
		openness = numpy.zeros([position.shape[0], distanceBins, angleBins]) if not flatten else numpy.zeros([position.shape[0], distanceBins * angleBins])
		for TR in range(position.shape[0]):
			if flatten:
				openness[TR, :] = GetAffordances(position[TR, :], view[TR, :], unavailableRegions, minDistance, maxDistance, distanceBins, angleBins, allocentric, flatten)
			else:
				openness[TR, :, :] = GetAffordances(position[TR, :], view[TR, :], unavailableRegions, minDistance, maxDistance, distanceBins, angleBins, allocentric, flatten)
		return openness

	# generate the vertices for the bins in allocentric space
	points = GenerateHardBinPoints(minDistance, maxDistance, distanceBins, angleBins, position, view)

	# generate polygons for the bins, consecutive near->far distances, starting at forward and going clockwise
	bins = MakeBinPolygons(points, angleBins, distanceBins, position)

	# use shapely to get intersections. The bins won't be truely circular, but I think the tradeoff is worth it.
	openness = numpy.ones([distanceBins, angleBins]) if not flatten else numpy.ones([distanceBins * angleBins])  # 1 is fully open, 0 is fully closed
	for d in range(distanceBins):
		for a in range(angleBins):
			if (bins[a][d].intersects(unavailableRegions)):
				aRot = a + 0  # because of the way I index the angle bins, they're off by one
				if aRot >= angleBins:
					aRot -= angleBins
				if not flatten:
					openness[d, aRot] = 1 - unavailableRegions.intersection(bins[a][d]).area / bins[a][d].area
				else:
					openness[d * angleBins + aRot] = 1 - unavailableRegions.intersection(bins[a][d]).area / bins[a][d].area

	return openness


def MakeRouteFeatures(segment, powers = (0.5, 1, 2), includeSegment = True, includeVRamps = True, extraVRampPowers = (1.0 / 3, 3)):
	"""
	Makes route progression features Features include: segment, ramp up/down from 0->1 along route progression,
	Raising the ramp up/down powers, arrival indicators, and new destination indicators
	@param segment: 			1d array<bool>, is each TR in a segment?
	@param powers: 				array<float>, powers to which to raise the ramping
	@param includeSegment:		bool, include the original segment features?
	@param includeVRamps:		bool, include features of ramps that go to 0 in the midpoint of sequence?
	@param extraVRampPowers:	array<float>, extra powers to which to raise the V ramps to
	@return: 	[t x n] features
	"""
	print('This function is deprecated in favor of the one in FeatureExtraction.PathIntegration')

	nTRs = len(segment)
	nFeatures = 2 + 2 * len(powers) + includeSegment		# 2 for arrival/new, 2 * powers for ramp up/down
	out = numpy.zeros([nTRs, nFeatures], numpy.float32)

	diffs = numpy.zeros(nTRs)
	diffs[1:] = numpy.diff(segment.astype(numpy.float32))
	out[:, 0] = diffs > 0	# new destinations
	out[:, 1] = diffs < 0	# arrivals
	if (segment[0] > 0):	# started with a destination
		out[0, 0] = 1

	rampUp = numpy.zeros([nTRs])
	rampDown = numpy.zeros([nTRs])
	if segment[-1] > 0:
		rampDown[-1] = 1	# extra 1 to equalize normalization for segments that run into the end of the data
	if (segment[0] > 0):	# started with a destination
		rampDown[0] = 1
		rampUp[0] = 1

	for i in range(1, nTRs):	# make ramps
		if segment[i]:
			rampUp[i] = rampUp[i - 1] + 1
	for i in range(nTRs - 2, -1, -1):
		if segment[i]:
			rampDown[i] = rampDown[i + 1] + 1

	if not (numpy.max(rampUp) == numpy.max(rampDown)):
		print('Wonky ramp values')

	# normalize ramp values
	scale = 1
	for i in range(nTRs):
		if out[i, 0] > 0:			# is the start of a new sequence
			scale = rampDown[i]		# the ramp down will have the normalizer for this sequence
		rampDown[i] /= scale
		rampUp[i] /= scale

	for i in range(len(powers)):	# fill out
		out[:, 2 + i * 2] = rampUp ** powers[i]
		out[:, 2 + i * 2 + 1] = rampDown ** powers[i]

	if includeSegment:
		out[:, -1] = segment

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

		retVal = numpy.hstack((out, rampVpowers))
		del out
		return retVal

	return out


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
	@param TRFactor:			int, number of samples in navSegments in 1 TR, used for working with framewise info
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

	# the first two are indicator variables for whether the subject is in a turn and the next upcoming turn
	features = [timeFeatures[:, :3], timeFeatures[:, 27:30]] + [numpy.power(ramps, power) for power in powers]
	return numpy.hstack(tuple(features))


def MakePhaseRouteFeatures(isSegment, position = None, compressions = [1, 2, 4, 8], space = True, time = True, downsampling = None, resampler = signal.resample):
	"""
	Makes phase-based features for route progression
	@param isSegment: 		array<float>, is each TR or frame in a navigation segment? can be TR or frame data
	@param position: 		[n x 1+] array? of position, needed only for space. can be TR or frame data
	@param compressions: 	list<float>, numbers of cycles to go through in each route
	@param space: 			bool, make space progression based features? requires positions to be not None
	@param time: 			bool, make time progression based features?
	@param downsampling:	int?, number of TRs to downsample to if we are working with frame data
	@param resampler:		function(array, int)?, 1d resampler function. If it's a function with more args, make a wrapper
	@return:
	"""
	print('This has been deprecated in favor of the function in FeatureExtraction.PathIntegration')

	if (position is not None):
		if (len(isSegment) != position.shape[0]):
			raise ValueError('segment and position have different number of samples')

	if space and (position is None):
		raise ValueError('Space-based features need a position value')
	nFeatures = len(compressions) * 2 * (space + time)	# multiple by 2 because sine + cosine

	out = numpy.zeros([len(isSegment), nFeatures])
	if space:
		spaceLinear = MakeSpatialRouteFeatures(position, isSegment)[:, 0] * 2 * numpy.pi
		for i in range(len(compressions)):
			out[:, i * 2] = numpy.sin(spaceLinear * compressions[i])
			out[:, i * 2 + 1] = numpy.cos(spaceLinear * compressions[i])
	if time:
		timeLinear = MakeRouteFeatures(isSegment)[:, 4] * 2 * numpy.pi
		offset = 0 if (not space) else len(compressions) * 2
		for i in range(len(compressions)):
			out[:, i * 2 + offset] = numpy.sin(timeLinear * compressions[i])
			out[:, i * 2 + 1 + offset] = numpy.cos(timeLinear * compressions[i])

	out[isSegment < 1, :] = 0	# cosines need to be zeroed out if not down during up/down-sampling

	if downsampling is not None:
		downsampled = numpy.zeros([downsampling, nFeatures])
		for i in range(nFeatures):
			downsampled[:, i] = resampler(out[:, i], downsampling)
		return downsampled

	return out


def MakePhaseTurnFeatures(isSegment, turnString, position = None, compressions = [1, 2, 4, 8], space = True, time = True, downsampling = None, resampler = signal.resample):
	"""
	Make phase-based features for progression to next turn
	@param isSegment:		array<float>, is each TR in a navigation segment?
	@param turnString:		str, hand labelled thing of turns
	@param position: 		[n x 1+] array? of position, needed only for space
	@param compressions: 	list<float>, numbers of cycles to go through in each route
	@param space: 			bool, make space progression based features? requires positions to be not None
	@param time: 			bool, make time progression based features?
	@param downsampling:	int?, number of TRs to downsample to if we are working with frame data
	@param resampler:		function(array, int)?, 1d resampler function. If it's a function with more args, make a wrapper
	@return:
	"""

	if space and (position is None):
		raise ValueError('Space-based features need a position value')

	nFeatures = len(compressions) * 6 * (space + time)	# multiple by 6 because sine + cosine for each type of turn
	out = numpy.zeros([len(isSegment), nFeatures])

	TRFactor = 1
	if downsampling is not None:
		TRFactor = len(isSegment) / downsampling

	linearTimeFeatures = MakeTurnFeatures(turnString, isSegment, TRFactor = TRFactor)
	if space:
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
	if time:
		for turnType in range(3):
			offset = 0 if not space else len(compressions) * 6	# if space, these time features come in the second half
			linear = linearTimeFeatures[:, 9 + turnType * 2] * 2 * numpy.pi
			mask = (linear > 0).astype(float)
			for i in range(len(mask) - 1):
				if mask[i + 1] > 0 and mask[i] == 0:
					mask[i] = 1
			for i in range(len(compressions)):
				out[:, offset + turnType * len(compressions) * 2 + i * 2] = numpy.sin(linear * compressions[i])
				out[:, offset + turnType * len(compressions) * 2 + i * 2 + 1] = numpy.cos(linear * compressions[i])
				out[mask < 1, offset + turnType * len(compressions) * 2 + i * 2 + 1] = 0
	# zero out the cosines
	out[isSegment == 0, :] = 0 							# zero out the bits not in segments
	isInTurn = numpy.sum(linearTimeFeatures[:, :3], 1)  # these are indicator variables that the subject is in a turn
	out[isInTurn > 0, :] = 0  							# zero out the bits where the subject is in a turn

	if downsampling is not None:
		downsampled = numpy.zeros([downsampling, nFeatures])
		for i in range(nFeatures):
			downsampled[:, i] = resampler(out[:, i], downsampling)
		return downsampled

	return out


def GetGridCenters(xlim, ylim, spacing, xOffset = 0.0, yOffset = 0.0, rotation = 0, hexagonal = True):
	"""
	Calculates the centers of a hexagonal grid tiling. The reference point determines the phase of the grid.

	@param xlim:		[xmin, xmax] of range to calc centers
	@param ylim:		[ymin, ymax] of range to calc centers
	@param spacing:		[spacing between tile centroids
	@param xOffset:		x-position of reference point as fraction of spacing
	@param yOffset:		y-position of reference point as fraction of spacing
	@param rotation:	rotation in degrees of the grid
	@param hexagonal:	hexagonal grid? else rectangular
	@return:			Nx2 array of [x, y] centers
	"""

	# convert from fraction of spacing to units
	xOffset = xOffset * spacing
	yOffset = yOffset * spacing

	# calc with ref at (0, 0)
	xlim = numpy.array(xlim).astype(numpy.float32) - xOffset
	ylim = numpy.array(ylim).astype(numpy.float32) - yOffset

	# rotation of the grid
	rotation = -1 * numpy.mod(rotation, 60)  # -1 multiplication to rotate counterclockwise
	rotation = rotation * numpy.pi / 180
	xlim /= numpy.cos(rotation)  # enlarge limits to account for rotation
	ylim /= numpy.cos(rotation)

	yLineSpacing = spacing * numpy.sqrt(3) / 2.0 if hexagonal else spacing

	# include extra lines on all sides to ensure good coverage of the specified region
	xPoints = numpy.hstack((numpy.arange(-spacing, xlim[0] - spacing, -spacing)[::-1], numpy.arange(0, xlim[1] + spacing, spacing)))
	yPoints = numpy.hstack((numpy.arange(-yLineSpacing, ylim[0] - yLineSpacing, -yLineSpacing)[::-1], numpy.arange(0, ylim[1] + yLineSpacing, yLineSpacing)))

	xx, yy = numpy.meshgrid(xPoints, yPoints)
	nLines = xx.shape[0]
	pointsPerLine = xx.shape[1]
	if hexagonal:  # shift odd-numbered lines by 1/2 spacing to create hexagonal tiling
		for i in range(nLines):
			if numpy.mod(numpy.round(yy[i, 0] / yLineSpacing), 2) > 0.25:
				xx[i, :] -= spacing / 2.0

	centers = numpy.zeros([nLines * pointsPerLine, 2])
	for i in range(nLines):
		for j in range(pointsPerLine):
			centers[i * pointsPerLine + j, 0] = xx[i, j] * numpy.cos(rotation) - yy[i, j] * numpy.sin(rotation) + xOffset
			centers[i * pointsPerLine + j, 1] = xx[i, j] * numpy.sin(rotation) + yy[i, j] * numpy.cos(rotation) + yOffset

	# thi
	# # prune centers that are not in the original specified bounds
	# for i in range(nLines * pointsPerLine):
	# 	if not inRange(centers[i, 0], xlimRaw * 1.1) or not inRange(centers[i, 1], ylimRaw * 1.1):
	# 		numpy.delete(centers, i, 0)

	# print('Spacing {}, {} units'.format(spacing, centers.shape[0]))
	return centers


def GetGridCentersTile(xlim, ylim, spacing, xref = 0.0, yref = 0.0, rotation = 0, distanceTile = 1, rotationTile = 1, hexagonal = True):
	"""
	Like getGridCenters, but tile the triangle with offsets by baseline and rotation
	@param xlim:			[xmin, xmax] of range to calc centers
	@param ylim:			[ymin, ymax] of range to calc centers
	@param spacing:			spacing between tile centroids
	@param xref:			x-position of reference point as fraction of spacing
	@param yref:			y-position of reference point as fraction of spacing
	@param rotation:		rotation in degrees of the grid
	@param distanceTile:	int, number of tiles across a single spacing to tile
	@param rotationTile:	int, number degree rotations to tile
	@param hexagonal:		hexagonal grid? Else rect
	@return:				list<array>, [x, y] centers of different iterations of these grid centers
	"""
	if (distanceTile == 1) and (rotationTile == 1):
		return [GetGridCenters(xlim, ylim, spacing, xref, yref, rotation, hexagonal)]

	horizontalDistanceSpacing = 1.0 / distanceTile
	verticalDistanceSpacing = horizontalDistanceSpacing * numpy.sqrt(3) / 2.0
	angleSpacing = 60.0 / rotationTile
	centers = []
	for tileLayer in range(distanceTile):
		# think of layers of Pascal's triangle eminating from the origin.
		# conveinently, distancetile also tells use how many points are in the last layer of the inner tile
		for dotInLayer in range(tileLayer + 1):
			# start on horizontal and then go up the layer
			dy = dotInLayer * verticalDistanceSpacing
			dx = horizontalDistanceSpacing * (tileLayer - dotInLayer * 0.5)
			for angle in range(rotationTile):
				print('spacing {}, tile {}/{}, dot {}/{}, angle {}/{}'.format(spacing, tileLayer + 1, distanceTile, dotInLayer + 1, tileLayer + 1, angle + 1, rotationTile))
				centers.append(GetGridCenters(xlim, ylim, spacing, xref + dx, yref + dy, rotation + angle * angleSpacing, hexagonal))
	tileLayer = distanceTile
	for dotInLayer in range(1, tileLayer):  # for the last layer between the next two repeats of the (0, 0) reference point, we only need to do the ones between them
		# start on horizontal and then go up the layer
		dy = dotInLayer * verticalDistanceSpacing
		dx = horizontalDistanceSpacing * (tileLayer - dotInLayer * 0.5)
		for angle in range(rotationTile):
			print('spacing {}, tile {}/{}, dot {}/{}, angle {}/{}'.format(spacing, tileLayer + 1, distanceTile, dotInLayer + 1, tileLayer + 1, angle + 1, rotationTile))
			centers.append(GetGridCenters(xlim, ylim, spacing, xref + dx, yref + dy, rotation + angle * angleSpacing, hexagonal))
	return centers


def GetPyramid(xlim, ylim, spacings, xref = 0.0, yref = 0.0, rotation = 0, hexagonal = True, distanceTile = 1, rotationTile = 1):
	"""
	Gets the centers of a pyramid of hexagonal tiling.

	@param xlim:			[xmin, xmax] of range to calc centers
	@param ylim:			[ymin, ymax] of range to calc centers
	@param spacings:		list of spacing between tile centroids
	@param xref:			x-position of reference point as fraction of spacing
	@param yref:			y-position of reference point as fraction of spacing
	@param rotation:		rotation in degrees of the grid
	@param indicators:		indicator values in 3rd column for each pyramid. Stdevs or indices.
	@param hexagonal:		hexagonal grid? Else rect
	@param distanceTile:	int, number of tiles across a single spacing to tile
	@param rotationTile:	int, number degree rotations to tile
	@return:				list<list<[Nx2] array>>, each array corresponds to the centers of a single grid cell, each list of arrays is for one layer
	"""
	centers = []
	for i in range(len(spacings)):
		spacing = spacings[i]
		centers.append(GetGridCentersTile(xlim, ylim, spacing, xref, yref, rotation, distanceTile, rotationTile, hexagonal))

	return centers


def GetGridPyramidResponses(position, xlim, ylim, spacings, xref = 0.0, yref = 0.0, rotation = 0, stdevs = None, hexagonal = True, distanceTile = 3, rotationTile = 3):
	"""
	Gets the response of a population of Grid cells. If stdevs are not specified,
	we assume it to be 1/10 of the spacing

	@param position:		[time x 2] of spatial positions across time
	@param xlim:			[xmin, xmax] of range to calc centers
	@param ylim:			[ymin, ymax] of range to calc centers
	@param spacings:		list of spacing between tile centroids
	@param xref:			x-position of reference point as fraction of spacing
	@param yref:			y-position of reference point as fraction of spacing
	@param rotation:		rotation in degrees of the grid
	@param stdevs:
	@param hexagonal:		hexagonal grid? Else rect
	@param distanceTile:	int, number of tiles across a single spacing to tile
	@param rotationTile:	int, number degree rotations to tile
	@return:				[time x nGridCells] responses
	"""
	if stdevs is None:
		stdevs = numpy.array(spacings) / 10.0

	xlim = numpy.array(xlim).astype(float)
	ylim = numpy.array(ylim).astype(float)

	# the grid cell generation assumes centering at (0, 0)
	xCenter = numpy.mean(xlim)
	yCenter = numpy.mean(ylim)

	position = numpy.array(position, dtype = float)

	position[:, 0] -= xCenter
	position[:, 1] -= yCenter
	xlim -= xCenter
	ylim -= yCenter

	nTimePoints = position.shape[0]
	print('generating cell tunings')
	centers = GetPyramid(xlim, ylim, spacings, xref, yref, rotation, hexagonal, distanceTile, rotationTile)
	nCells = numpy.sum(range(distanceTile + 1)) + distanceTile - 1  # number of spatial tiling cells
	responses = numpy.zeros([nTimePoints, len(spacings) * nCells * rotationTile])
	print('calculating cell responses')
	for layer in range(len(spacings)):
		for cell in range(len(centers[layer])):
			nCells = centers[layer][cell].shape[0]
			response = numpy.zeros([nTimePoints, nCells])
			denominators = 2 * numpy.power(stdevs[layer], 2)

			for t in range(nTimePoints):
				x = position[t, 0]
				y = position[t, 1]
				numerator = numpy.power(x - centers[layer][cell][:, 0], 2) + numpy.power(y - centers[layer][cell][:, 1], 2)
				response[t, :] = numpy.exp(-1 * numerator / denominators)
			responses[:, layer * len(centers[layer]) + cell] = numpy.sum(response, 1)
			print('Cell {}/{}, layer {}/{}'.format(cell + 1, len(centers[layer]), layer + 1, len(spacings)))
	return responses


def MakeSpatialRouteFeatures(position, isSegment, includeV = True, extraPowers = (1.0/3.0, 0.5, 2, 3)):
	"""
	Like MakeRouteFeatures, but values change based on percentage of distance travelled towards the goal
	as opposed to percent time elapsed towards the goal
	@param position: 	[n x 1+] array, position over time
	@param isSegment: 	[n x 1] array, is each TR a navigational segment?
	@param includeV:	bool, include V-shaped features?
	@param extraPowers:	list,float>, extra powers to raise the values to
	@return: 	[n x 2+] array of ramp up/down features and also V invert features
	"""

	# integrate position to get distance travelled and reset for every segment
	diffs = numpy.abs(numpy.insert(numpy.diff(position, 1, 0), 0, 0, 0))  # insert to keep same number of TRs
	for i in range(1, diffs.shape[0]):
		if isSegment[i]:
			diffs[i, :] += diffs[i - 1, :]
		else:
			diffs[i, :] = 0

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

	rampDown = 1 - rampUp
	for i in range(len(rampDown) - 1):
		if (rampDown[i] == 1) and (rampDown[i + 1] == 1):
			rampDown[i] = 0

	features = None
	if includeV:
		rampV = numpy.abs(0.5 - rampUp) * 2
		temp = rampV.copy()
		for i in range(1, len(rampV) - 1):
			if (temp[i] == 1) and (temp[i + 1] == 1) and (temp[i - 1] == 1):
				rampV[i] = 0
		rampV[0] = 0
		features = numpy.vstack((rampUp, rampDown, rampV)).transpose()
	else:
		features = numpy.vstack((rampUp, rampDown)).transpose()

	return numpy.hstack(tuple([features] + [features ** power for power in extraPowers]))


def GetFuturePath(**args):
	"""
	Placeholder
	@param args:
	@return:
	"""
	print('This function has been moved to FeatureExtraction.Spatial')