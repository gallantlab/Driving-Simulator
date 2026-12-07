from __future__ import print_function
import numpy
from scipy import stats

def invGaussian(y, mu = 0, sigma = 1):
	"""
	Calculates the values that leads to the y on a particular Gaussian

	@param y:		float, Gaussian function value
	@param mu: 		float, mean of Gaussian
	@param sigma: 	float, stdev of Gaussian
	@return: float, x, where N(x | mu, sigma) = y
	"""
	y = abs(y)	# might not be good but....
	return mu + numpy.sqrt(-2 * sigma * sigma * numpy.log(y))# * numpy.sqrt(2 * numpy.pi * sigma * sigma)))

def getXFromRatioOfTwoGaussians(ratio, mew, sigma1, mewtwo, sigma2):
	"""
	Given the ratio between the value of two gaussians, calculates the X that leads to that ratio.
	Assumes that the value is between the means of the two gaussians.

	@param ratio:		float, ratio of N1(X) to N2(x)
	@param mew:			float, mu1
	@param mewtwo:		float, mu2 - ha mewtwo. should be that mew < mewtwo
	@param sigma1:		float
	@param sigma2:		float
	@return:	x-value
	"""
	k = 2 * (sigma1 * sigma1) * (sigma2 * sigma2) * numpy.log(ratio)

	# this turns into a quadratic equation
	a = sigma1 * sigma1 - sigma2 * sigma2
	b = 2 * (sigma2 * sigma2 * mew - sigma1 * sigma1 * mewtwo)
	c = sigma1 * sigma1 * mewtwo * mewtwo - sigma2 * sigma2 * mew * mew - k

	if sigma1 == sigma2:
		x = -c / b
		return x

	d = numpy.sqrt(b ** 2 - 4 * a * c)

	x1 = (-b + d) / (2 * a)
	x2 = (-b - d) / (2 * a)

	if (x1 > mew) and (x1 < mewtwo):
		return x1
	else:
		return x2

def inverse(matrix, alpha = 0.0, tolerance = 1e-9, double = True):
	"""
	Matrix inversion with optional regularization parameter
	from robert's code

	@param matrix:
	@param alpha:
	@param tolerance:
	@param double:		bool, use double precision?
	@return:
	"""
	if not double:
		matrix = matrix.astype(numpy.float32)

	eigenVal, eigenVect = numpy.linalg.eigh(matrix)

	eigenVect = eigenVect[:, ::-1].real
	eigenVal = eigenVal[::-1].real

	# throw out super small values
	eigenVect = eigenVect[:, eigenVal > tolerance]
	eigenVal = eigenVal[eigenVal > tolerance]

	regularized = eigenVal + alpha
	inv = 1.0 / regularized
	inv /= inv.sum()
	inv *= matrix.shape[0]

	inv = numpy.diag(inv)

	return numpy.dot(numpy.dot(eigenVect, inv), eigenVect.transpose())

def determinant(matrix, alpha = 0.0, tolerance = 1e-9, double = True):
	"""
	Matrix determinant with optional regularization parameter. Used in conjunction with inverse
	@param matrix:
	@param alpha:
	@param tolerance:
	@param double: 		bool, use double precision?
	@return:
	"""

	if double:
		matrix = matrix.astype(numpy.float64)
	else:
		matrix = matrix.astype(numpy.float32)

	if alpha == 0:
		return numpy.linalg.det(matrix)

	eigenVal, eigenVect = numpy.linalg.eigh(matrix)

	eigenVect = eigenVect[:, ::-1].real
	eigenVal = eigenVal[::-1].real

	# throw out super small values
	eigenVect = eigenVect[:, eigenVal > tolerance]
	eigenVal = eigenVal[eigenVal > tolerance]

	regularized = eigenVal + alpha

	# determinant is the product of all the eigenvalues!
	return numpy.prod(regularized)

def pairwiseMahalanobisDistance(setA, setB, precision = None, generalized = False, double = False):
	"""
	Pairwise Mahalanobis distance between observations in the rows of setA and setB.
	rows are compared, set A and B must share the same feature dimensions
	copied from robert's code

	@param setA: 		2d array, [n x A]
	@param setB: 		2d array, [m x A]
	@param precision: 	2d array, [A x A] inverse covariance matrix, if none, is identity
	@param generalized:	bool, return the generalized squared interpoint distance (MD^2) instead of MD?
	@param double:		bool, double instead of single floating point precision?
	@return:	2D array [n x m] distance matrix between observations
	"""
	if precision is None:
		precision = numpy.eye(setA.shape[0])

	if not double:
		setA = setA.astype(numpy.float32)
		setB = setB.astype(numpy.float32)
		precision = precision.astype(numpy.float32)

	nAobservations = setA.shape[0]
	nBobservations = setB.shape[0]
	distances = numpy.zeros([nAobservations, nBobservations])
	for i in range(nAobservations):		# vector differences
		for j in range(nBobservations):
			difference = setA[i, :] - setB[j, :]
			distance = numpy.dot(numpy.dot(difference.transpose(), precision), difference)
			distances[i, j] = distance if generalized else numpy.sqrt(distance)
	return distances

def mahalanobisDistance(point, mean, precision = None, generalized = False):
	"""
	gets the Mahalanobis distance of a point to a distribution

	@param point:		1D array, point
	@param mean: 		1D array, mean of distribution
	@param precision: 	square array, inverse covar, if none, is identity
	@param generalized: bool, use generalized squared distance?
	@return: 			float, distance
	"""
	if precision is None:
		precision = numpy.eye(mean.shape[0])

	diff = point - mean

	squaredDistance = numpy.dot(numpy.dot(diff.transpose(), precision), diff)
	if generalized:
		return squaredDistance
	else:
		return numpy.sqrt(squaredDistance)

def KullbackLeiblerDivergenceMVN(mean1, cov1, mean2, cov2):
	"""
	Kullback-Leibler divergance between two MVNs, given N1 and N2, defined by mean1, cov1, mean2, and cov2,
	calculates D_KL(N1|N2) <- this is important to note because KL divergence is not symmetric
	@param mean1:	array, mean of first MVN
	@param cov1:	array, covariance of first MVN
	@param mean2:	array, mean of second MVN
	@param cov2:	array, covariance of second MVN
	@return:
	"""

	# see https://en.wikipedia.org/wiki/Multivariate_normal_distribution#Kullback-Leibler_divergence
	#  for calculations
	cov2inv = numpy.linalg.inv(cov2)
	term1 = numpy.trace(numpy.dot(cov2inv, cov1))
	meanDiff = mean2 - mean1
	term2 = numpy.dot(cov2inv, meanDiff)
	term2 = numpy.dot(meanDiff.transpose(), term2)
	term3 = numpy.log(numpy.linalg.det(cov2) / numpy.linalg.det(cov1))
	nDims = mean1.shape[0]

	return 0.5 * (term1 + term2 + term3 - nDims)

# see, this is where function overloading comes in handy
def KullbackLeiblerDivergenceEmpirical(pdf1, pdf2):
	"""
	Calculates the KL divergence between two empirical distributions, pdfs must be of equal size and bins
	must correspond to the same histogram bins, returns D_KL(PDF1|PDF2)
	@param pdf1:
	@param pdf2:
	@return:
	"""
	nSamples = pdf1.shape[0]
	divergence = 0
	for i in range(nSamples):
		if pdf1[i] == 0 or pdf2[i] == 0:
			continue
		divergence += pdf1[i] * numpy.log(pdf1[i] / pdf2[i])
	return divergence


def JensenShannonDivergence(mean1, cov1, mean2, cov2, distance = False, samples = 1000, simple = False):
	"""
	Jensen-Shannon divergence between two MVNs.
	Uses a monte carlo sampling to estimate the JSD, because the mixture distribution is
	the *sum* of two MVNs, and the pdf must be empirically estimated.
	@param mean1:
	@param cov1:
	@param mean2:
	@param cov2:
	@param distance:	bool, return JS distance instead of divergence? distance is sqrt of divergence
	@param samples:		int, number of samples to use for monte carlo sampling
	@param simple:		bool, use false mean for M and not monte carlo?
	@return:
	"""
	if simple:
		meanMean = 0.5 * (mean1 + mean2)
		meanCov =  0.5 * (cov1 + cov2)

		divergence = 0.5 * KullbackLeiblerDivergenceMVN(mean1, cov1, meanMean, meanCov) + 0.5 * KullbackLeiblerDivergenceMVN(mean2, cov2, meanMean, meanCov)

	# sampling code from https://stats.stackexchange.com/questions/345915/trying-to-implement-the-jensen-shannon-divergence-for-multivariate-gaussians
	else:
		# print('updated empirical JSD code')
		samples1 = stats.multivariate_normal.rvs(mean1, cov1, samples)
		samples2 = stats.multivariate_normal.rvs(mean2, cov2, samples)

		pdf1 = lambda x : stats.multivariate_normal.pdf(x, mean1, cov1, allow_singular = True)
		pdf2 = lambda x : stats.multivariate_normal.pdf(x, mean2, cov2, allow_singular = True)
		pdfMean = lambda x : 0.5 * (pdf1(x) + pdf2(x))

		KLD1Mean = lambda x : (1.0 / samples) * numpy.sum(numpy.log2(pdf1(x) / pdfMean(x)))
		KLD2Mean = lambda x : (1.0 / samples) * numpy.sum(numpy.log2(pdf2(x) / pdfMean(x)))

		divergence = 0.5 * (KLD1Mean(samples1) + KLD2Mean(samples2))

	if distance:
		return numpy.sqrt(divergence)
	else:
		return divergence

def JensenShannonDivergenceEmpirical(pdf1, pdf2, distance = False, direction = False):
	"""
	Gets the Jenson-shannon divergence/distance between two empirical distributions. pdfs must be using the same histograms
	@param pdf1:
	@param pdf2:
	@param distance:	bool, return the JS distance instead of divergence?
	@param direction:	bool, add a sign to the divergence? uses the difference in means (mean2 - mean1)
	@return:
	"""
	# normalize just in case
	pdf1 /= numpy.sum(pdf1)
	pdf2 /= numpy.sum(pdf2)
	meanPDF = (pdf1 + pdf2) / 2
	divergence = 0.5 * (KullbackLeiblerDivergenceEmpirical(pdf1, meanPDF) + KullbackLeiblerDivergenceEmpirical(pdf2, meanPDF))
	if distance:
		divergence = numpy.sqrt(divergence)
	if direction:
		# because only the relative change direction matters, the actual x-values doesn't matter
		xValues = numpy.linspace(0, pdf1.shape[0], pdf1.shape[0])
		mean1 = numpy.dot(xValues, pdf1) * pdf1.shape[0]
		mean2 = numpy.dot(xValues, pdf2) * pdf1.shape[0]
		divergence *= numpy.sign(mean2 - mean1)
	return divergence