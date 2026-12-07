from typing import List, Optional, Tuple
import numpy
from ..NavigationDemoLogParser import NavigationDemoLogParser, DrivingDemoLogParserBase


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

	return centers


def GetGridCentersTile(xlim, ylim, spacing, xref = 0.0, yref = 0.0,
					   rotation = 0, distanceTile = 1, rotationTile = 1, hexagonal = True):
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


def GetPyramid(xlim, ylim, spacings, xref = 0.0, yref = 0.0,
			   rotation = 0, hexagonal = True, distanceTile = 1, rotationTile = 1):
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


def GetGridPyramidNames(spacings: [List[float], numpy.ndarray], distanceTile: int = 3, rotationTile: int = 3) -> List[str]:
	"""
	Gets a list of the names for each feature in a grid pyramid
	@param spacings:
	@param distanceTile:
	@param rotationTile:
	@return:
	"""
	out = []
	for rotation in range(rotationTile):
		for layer in range(len(spacings)):
			for Qoffset in range(distanceTile):
				for Roffset in range(distanceTile):
					out.append('Grid Spacing {}, Spatial offset ({}, {}), Rotation offset {}'.format(int(spacings[layer]), Qoffset, Roffset, rotation))
	return out


def GetGridPyramidResponses(position: numpy.ndarray,
							spacings: [List[float], numpy.ndarray], stdevs: float = 0.1, distanceTile: int = 4, rotationTile: int = 3,
							rotationOffset: float = 0):
	"""
	Gets the response of a population of Grid cells. If stdevs are not specified,
	we assume it to be 1/10 of the spacing. Spatial phase is assumed to be 0.

	6/27/23: note that multiples of 3 distance tilings will double up on themselves, so default is a 4-tile for full rank

	@param position:		[time x 2] of spatial positions across time
	@param xlim:			[xmin, xmax] of range to calc centers
	@param ylim:			[ymin, ymax] of range to calc centers
	@param spacings:		list of spacing between tile centroids
	@param stdevs:			field width as a fraction of the spacing
	@param distanceTile:	int, number of tiles across a single spacing to tile
	@param rotationTile:	int, number degree rotations to tile
	@param rotationOffset:	float, rotation of the grid in degrees, 0 has an axis aligned with x axis
	@return:				[time x nGridCells] responses
	"""

	position = numpy.array(position, dtype = float)

	# projection to axial hexagonal coordinates QR
	projection = numpy.array([[2 / 3, 0], [-1 / 3, numpy.sqrt(3) / 3]])
	# projection from QR to cartesian XY
	invProject = numpy.array([[3 / 2, 0], [numpy.sqrt(3) / 2, numpy.sqrt(3)]])

	nTimePoints = position.shape[0]
	normalizedCenters = GetGridCenters((-1.5, 1.5), (-2.6, 2.6), 1.0)	# normalized centers for fields close to origin
	nCellsPerLayer = distanceTile ** 2 * rotationTile  					# number of spatial tiling cells
	responses = numpy.zeros([nTimePoints, len(spacings) * nCellsPerLayer])

	# stuff for gaussians
	denominators = 2 * numpy.power(stdevs, 2)

	# use projections into hexagonal axial space
	rotationStep = 60 / rotationTile
	offsetStep = 1.0 / distanceTile
	for rotation in range(rotationTile):
		angle = -1 * numpy.deg2rad(rotation * rotationStep + rotationOffset)
		rotationMatrix = numpy.array([[numpy.cos(angle), - numpy.sin(angle)],
									  [numpy.sin(angle), numpy.cos(angle)]])
		rotated = numpy.dot(rotationMatrix, position.transpose())
		hexagonalRotated = numpy.dot(projection, rotated)
		for layer in range(len(spacings)):
			# normalize grid size to 1
			hexagonalResized = hexagonalRotated / spacings[layer]
			for Qoffset in range(distanceTile):
				for Roffset in range(distanceTile):
					# modulo with fractional part
					hexagonalMod, _ = numpy.modf(hexagonalResized)
					# back to cartesian coordinates
					cartesianMod = numpy.dot(invProject, hexagonalMod).transpose()
					for t in range(nTimePoints):
						x = cartesianMod[t, 0]
						y = cartesianMod[t, 1]
						numerator = numpy.power(x - normalizedCenters[:, 0], 2) + numpy.power(y - normalizedCenters[:, 1], 2)
						responses[t, layer * nCellsPerLayer + rotation * distanceTile ** 2 + Qoffset * distanceTile + Roffset] = numpy.exp(-1 * numerator / denominators).sum()
					hexagonalResized[1, :] += offsetStep
				hexagonalResized[0, :] += offsetStep
				hexagonalResized[1, :] -= 1 # reset the R tiling
	return responses


def MakeGridCellFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, downsampleFromRaw: bool = True,
						 xRange: Tuple[float, float] = (-75000, 105000), yRange: Tuple[float, float] = (-100000, 100000),
						 spacings: numpy.ndarray = numpy.array([48000, 24000, 12000, 8000, 4000, 2000, 1000]),
						 distanceTile: int = 4, rotationTile: int = 3, stdevs: float = 0.1,
						 names: bool = False) -> [numpy.ndarray, List[str]]:
	"""
	Makes grid cell features. Will tile 3 repeats spatially and rotationally
	@param parser: 				navigation log parser object
	@param nTRs: 				number of TRs, if None will let parser decide
	@param downsampleFromRaw: 	get frame-by-frame responses and downsample from that, instead of average TR position?
	@param xRange: 				X range in cm over which to have cells
	@param yRange: 				Y range in cm over which to have cells
	@param spacings: 			desired cell spacings
	@param distanceTile:		number of tilings in space phase offset
	@param rotationTile:		number of tilings in angle phase
	@param stdevs:				desired cell field widths, default to 1/10 of spacing (because of tiling)
	@param names:				return names of features instead of the values?
	@return:	grid cells responses per TR
	"""
	if names:
		gridNames = GetGridPyramidNames(spacings, distanceTile, rotationTile)
		return ['Grid Cell {}'.format(grid) for grid in gridNames]

	if nTRs is None:
		nTRs = parser.nTRs

	positions = parser.RawPlayerPositions(nTRs) if downsampleFromRaw else parser.GetPlayerPositions(nTRs)

	gridResponses = GetGridPyramidResponses(positions[:, :2], spacings, stdevs, distanceTile, rotationTile)

	if downsampleFromRaw:
		out = numpy.zeros([nTRs, gridResponses.shape[1]])
		for TR in range(nTRs):
			start = int(TR * parser.FPS * 2.0045)
			end = start + int(parser.FPS * 2.0045)
			out[TR, :] = numpy.mean(gridResponses[start:end, :], 0)
		return out

	return gridResponses


def GetPlaceHexTiling(xmin: float, xmax: float, ymin: float, ymax: float, spacing: float) -> numpy.ndarray:
	"""
	Get the center of a bunch of dots that hexagonally tile the specified area with the specified spacing
	@param xmin: 	lower x bound of region
	@param xmax: 	upper x bound of region
	@param ymin: 	lower y bound of region
	@param ymax: 	upper y bound of region
	@param spacing: spacing of tiling
	@return:	2d array of [n, [x, y]] centers
	"""
	x1, y1 = numpy.meshgrid(numpy.arange(xmin, xmax, spacing), numpy.arange(ymin, ymax, spacing * numpy.sqrt(3)))
	x2, y2 = numpy.meshgrid(numpy.arange(xmin, xmax, spacing) + spacing / 2, numpy.arange(ymin, ymax, spacing * numpy.sqrt(3)) + spacing * numpy.sqrt(3) / 2)
	x = numpy.hstack((x1.flatten(), x2.flatten()))
	y = numpy.hstack((y1.flatten(), y2.flatten()))
	return numpy.vstack((x, y)).transpose()


def GetPlaceHexTilingPyramid(xlim: Tuple[float, float], ylim: Tuple[float, float], spacings: List[float]) -> [List[numpy.ndarray], List[numpy.ndarray]]:
	"""
	gets a pyradmif of different cell spacing tilings that cover the specified area
	@param xlim: 		[xmin, xmax] of region
	@param ymin: 		[ymin, ymax] of region
	@param spacings: 	list of spacings
	@return:
	"""
	centers = []
	for spacing in spacings:
		center = GetPlaceHexTiling(xlim[0], xlim[1], ylim[0], ylim[1], spacing)
		centers.append(center)
	return centers


def MakePlaceCellFeatures(parser: NavigationDemoLogParser, nTRs: Optional[int] = None, downsampleFromRaw: bool = True,
						  xRange: Tuple[float, float] = (-75000, 105000), yRange: Tuple[float, float] = (-100000, 100000),
						  spacings: numpy.ndarray = numpy.array([48000, 24000, 12000, 8000, 4000, 2000]),
						  stdevs: Optional[numpy.ndarray] = None, names: bool = False) -> [numpy.ndarray, List[str]]:
	"""
	Makes place cell features. Will hexagonally tile the map with cells and receptive fields.
	Unlike grid cell features, will not do rotation/translation tiling because place cells are not sensitive
	to directions, etc.
	@param parser: 				navigation log parser object
	@param nTRs: 				number of TRs, if None will let parser decide
	@param downsampleFromRaw: 	get frame-by-frame responses and downsample from that, instead of average TR position?
	@param xRange: 				X range over which to have cells
	@param yRange: 				Y range over which to have cells
	@param spacings: 			desired cell spacings
	@param stdevs:				standard deviation for width of fields, will default to ~ 1 / (2.355) of spacing such that halfway between fields is FWHM
	@return:	grid cells responses per TR
	"""

	if stdevs is None:
		stdevs = spacings / (2 * numpy.sqrt(2 * numpy.log(2)))

	xlim = numpy.array(xRange).astype(float)
	ylim = numpy.array(yRange).astype(float)

	# cell generation assumes centering at (0, 0)
	xCenter = numpy.mean(xlim)
	yCenter = numpy.mean(ylim)
	xlim -= xCenter
	ylim -= yCenter

	centers = GetPlaceHexTilingPyramid(xlim, ylim, spacings)
	denominators = []
	for i in range(len(centers)):
		denominators += [2 * stdevs[i] ** 2] * centers[i].shape[0]
	centersAllStacked = numpy.vstack(tuple(centers))
	denominators = numpy.array(denominators)

	if names:
		out = []
		for i in range(centersAllStacked.shape[0]):
			out.append('Place field X {} Y {} stdev {:.2f}'.format(centersAllStacked[i, 0], centersAllStacked[i, 1], numpy.sqrt(denominators[i] / 2)))
		return out

	nCells = centersAllStacked.shape[0]

	if nTRs is None:
		nTRs = parser.nTRs

	positions = parser.RawPlayerPositions(nTRs) if downsampleFromRaw else parser.GetPlayerPositions(nTRs)

	positions[:, 0] -= xCenter
	positions[:, 1] -= yCenter

	responses = numpy.zeros([positions.shape[0], nCells])
	for t in range(responses.shape[0]):
		x = positions[t, 0]
		y = positions[t, 1]
		numerator = numpy.power(x - centersAllStacked[:, 0], 2) + numpy.power(y - centersAllStacked[:, 1], 2)
		responses[t, :] = numpy.exp(-1 * numerator / denominators)

	if downsampleFromRaw:
		out = numpy.zeros([nTRs, responses.shape[1]])
		for TR in range(nTRs):
			start = int(TR * parser.FPS * 2.0045)
			end = start + int(parser.FPS * 2.0045)
			out[TR, :] = numpy.mean(responses[start:end, :], 0)
		return out

	return responses