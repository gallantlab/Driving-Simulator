from glob import glob
import os
import numpy
from skimage import io
import cottoncandy
import multiprocessing

from Eyetracking import EyetrackingCalibrator, Eyetracker

from .. import VideoTrimmer


# stuff for extracting features from videos and logs
def MakeVideoFrames(sourceFolder, TTLs, TR = 2.0045, destinationFolder = None, extension = 'mkv'):
	"""
	Gets all screencaps and writes out individual frames.
	@param sourceFolder: 		str, source in which to look for files, top level data folder
	@param TTLs:				int, number of TRs
	@param TR:					float, length of TRs
	@param destinationFolder: 	str? folder to go into, if None, is a folder named Frames in source
	@param extension:			str, file format
	@return:
	"""

	videos = glob(os.path.join(sourceFolder, '*.{}'.format(extension)))
	if (len(videos) < 1):
		print('No videos found')
		return
	videos.sort()

	if destinationFolder is None:
		destinationFolder = os.path.join(sourceFolder, 'Frames', 'run {}/')

	for i in range(len(videos)):
		print(videos[i])
		trimmer = VideoTrimmer.VideoTrimmer(videos[i], int(TTLs * TR), destinationFolder.format(i + 1))
		trimmer.TrimToFrames()


def RecenterFrames(sourceFolder, delays, durations, starts):
	"""
	Recenter frames with eyetracking. Assumes the calibration files have been saved out previously
	@param sourceFolder:	str, top level data folder
	@param delays:			list<float>, best delays to use
	@param durations:		list<float>, best durations to use
	@param starts:			list<tuple<int, int, int, int>>, start timestamps
	@return:	list<numpy.array> eyetraces
	"""
	traces = []

	calibrations = glob(os.path.join(sourceFolder, 'Eyetracking', 'calibration*'))
	calibrations.sort()
	if (len(calibrations) < 1):
		print('Not calibration files')
		return
	frameFolders = glob(os.path.join(sourceFolder, 'Frames', 'run*'))
	frameFolders.sort()
	if (len(frameFolders) < 1):
		print('No frames')
		return
	if (len(frameFolders) != len(calibrations)):
		print('Calibration - frame numbers mismatch')
		return

	for run in range(len(frameFolders)):
		print('Run {}'.format(run + 1))
		calibrator = EyetrackingCalibrator.EyetrackingCalibrator(None,
																 starts[run][0], calibrationDelay = delays[run], calibrationDuration = durations[run],
																 calibrationPositions = EyetrackingCalibrator.EyetrackingCalibrator.GeneratePoints(),
																 calibrationOrder = EyetrackingCalibrator.EyetrackingCalibrator.CalibrationOrder35,
																 templates = True)
		calibrator.Load(calibrations[run])
		calibrator.EstimateCalibrationPointPositions()
		calibrator.Fit(searchThreshold = 0)
		print(calibrator.bestError)

		# recenter frames
		frameFiles = glob(os.path.join(frameFolders[run], '*'))
		frameFiles.sort()
		frames = []
		for frame in range(len(frameFiles)):
			frames.append(io.imread(frameFiles[frame]))
		frames = numpy.array(frames)
		eyetracker = Eyetracker.Eyetracker(calibrator = calibrator, dataPupilFinder = calibrator.pupilFinder,
										   calibrationStart = starts[run][0], dataStart = starts[run][0])
		eyetracker.RecenterFrames(frames, os.path.join(sourceFolder, 'Frames Recentered', 'run {}/'.format(run + 1)))

		# remap gaze locations
		firstFrame = calibrator.pupilFinder.FindOnsetFrame(starts[run][0][0], starts[run][0][1], starts[run][0][2], starts[run][0][3])
		trace = calibrator.pupilFinder.GetTraces()[firstFrame:, :]
		traces.append(calibrator.TransformToScreenCoordinates(trace = trace))
		del calibrator

	return traces


def ReadImageToGrayscale(imageFile):
	"""
	Reads an rgb image to grayscale. Conversion done using meaning across color channels
	@param imageFile: 	str, file location
	@return: 	numpy.array<uint8>
	"""
	image = io.imread(imageFile)[:, :, :3]
	image = numpy.mean(image, 2)
	return image.astype(numpy.uint8)


def UploadVideoFrames(sourceFolder, cloudDestination, cloud = None):
	"""
	Uploads frames as numpy array to s3
	@param sourceFolder: 		str, top level experiment data folder
	@param cloudDestination: 	str, path in cotton candy
	@param cloud:				cottoncandy interface?, if None will make a default
	@return:
	"""
	rawFrameFolders = glob(os.path.join(sourceFolder, 'Frames', 'run*'))
	recenteredFrameFolders = glob(os.path.join(sourceFolder, 'Frames Recentered', 'run*'))
	if (len(rawFrameFolders) == 0):
		print('No frames')
		return
	if (len(rawFrameFolders) != len(recenteredFrameFolders)):
		print('unequal numbers of raw and recentered runs')
		return

	rawFrameFolders.sort()
	recenteredFrameFolders.sort()


	def UploadSingle(run, rawFolder, recenteredFolder, destination, bucketName = None):
		"""
		Upload a single folder
		@param run:					int, run index
		@param rawFolder:			str, raw frames folder
		@param recenteredFolder:	str, recentered frames folder
		@param destination:			str, destination in cloud
		@param bucketName:			str, bucket to put files into
		@return:
		"""
		thisCloud = cottoncandy.get_interface(bucketName) if bucketName is not None else cottoncandy.get_interface()

		print(run)
		files = glob(os.path.join(rawFolder, '*'))
		files.sort()
		# to make ME features that are the same size for recentered and non-recentered, these ones need to be padded
		frameData = numpy.ones([len(files), 96 * 2, 256], numpy.uint8) * 25
		for i in range(len(files)):
			frameData[i, 48:144, 64:192] = ReadImageToGrayscale(files[i])
		thisCloud.upload_raw_array(destination + '/raw-frames-{}.rpy'.format(run), frameData)

		files = glob(os.path.join(recenteredFolder, '*'))
		files.sort()
		for i in range(len(files)):
			frameData[i, :, :] = ReadImageToGrayscale(files[i])
		thisCloud.upload_raw_array(destination + '/raw-frames-recentered-{}.rpy'.format(run), frameData)
		del frameData

	# pool = multiprocessing.Pool(processes = 4)
	for run in range(len(rawFrameFolders)):
		# pool.apply_async(UploadSingle, args = (run,
		# 									   rawFrameFolders[run],
		# 									   recenteredFrameFolders[run],
		# 									   cloudDestination,
		# 									   cloud.bucket_name if cloud is not None else None))
		UploadSingle(run,
					   rawFrameFolders[run],
					   recenteredFrameFolders[run],
					   cloudDestination,
					   cloud.bucket_name if cloud is not None else None)
	# pool.close()
	# pool.join()