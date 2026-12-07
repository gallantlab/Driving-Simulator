import numpy
import re
from skimage import io

class MapParser(object):
	"""
	Parses the map images from carla to get some sort of information out of them
	"""
	def __init__(self, mapFileName, mapInfoFileName):
		"""
		Constructor
		@param mapFileName:			str, map image file
		@param mapInfoFileName: 	str, map info text file
		"""
		self.map = io.imread(mapFileName)[:, :, 1]	# we really don't care about colors here

		mapInfoFile = open(mapInfoFileName)

		line = mapInfoFile.readline()		# first line is map name
		self.mapName = line.split()[3]

		line = mapInfoFile.readline()		# second line is map size in pixels
		tokens = re.split('[ x]', line)
		x = tokens[2]
		y = tokens[3]
		self.mapWidth = int(x.replace(',', ''))
		self.mapHeight = int(y.replace(',', ''))
		if (self.mapWidth != self.map.shape[1] or self.mapHeight != self.map.shape[0]):
			raise ValueError("Map size mismatch")

		line = mapInfoFile.readline()		# 3rd line is map scale (pixel-to-cm conversion)
		self.mapScale = float(line.split()[2])

		line = mapInfoFile.readline()		# 4th line is world-to-map transform
		tokens = re.split('[(|), ]', line)
		self.translation = numpy.array([float(tokens[9]), float(tokens[10]), float(tokens[11])])
		self.rotation = numpy.array([float(tokens[12]), float(tokens[13]), float(tokens[14])])
		self.scale = numpy.array([float(tokens[15]), float(tokens[16]), float(tokens[17])])
		if (numpy.sum(self.rotation) != 0):
			print('Non-zero rotation, this is borky')

		line = mapInfoFile.readline()		# 5th line is map offset (note, idk why this and the px-to-cm conversion are separate from the transform but w/e)
		tokens = re.split('[()= ]', line)
		self.offset = numpy.array([float(tokens[6]), float(tokens[8]), float(tokens[10])])


	def GetWorldLocation(self, x, y):
		"""
		For a pixel on the map, return the world location. See URoadMap::GetWorldLocation
		@param x: 	int, pixel x
		@param y: 	int, pixel y
		@return: 	3d vector<float, float, float> world location
		"""

		# scale up from pixel to centimeter
		x *= self.mapScale
		y *= self.mapScale

		vector = numpy.array([x, y, 0]) + self.offset

		# lol Unreal transform has a "InverseTransformPosition" function

		# // do backward operation when inverse, translation -> rotation -> scale
		# FORCEINLINE FVector FTransform::InverseTransformPosition(const FVector &V) const
		# {
		# 	DiagnosticCheckNaN_All();
		# 	return (Rotation.UnrotateVector(V - Translation)) * GetSafeScaleReciprocal(Scale3D);
		# }

		vector -= self.translation
		# assume zero rotation b/c why in the world would it be rotated and to make my life faster
		vector /= self.scale
		return vector


	def GetPixelLocation(self, x, y):
		"""
		For a given world location (x, y), get the pixel location on the map
		@param x: 	float, world x location
		@param y: 	float, world y location
		@return: 	2d vector<int, int>, map pixel location
		"""

		vector = numpy.array([x, y, 0], numpy.float64)
		vector *= self.scale
		vector += self.translation
		vector -= self.offset
		# again, assume zero rotation
		vector /= self.mapScale

		return vector[:2].astype(numpy.int32)	# integer pixel indices